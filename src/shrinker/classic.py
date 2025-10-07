"""
Classic Test Case Shrinker

Finds minimal failing examples using systematic shrinking strategies.
Implements greedy, strategy-based shrinking with explicit control over
reduction methods.
"""
import copy
import time
from typing import Dict, Any, List, Optional
from rich.console import Console
import tiktoken
from ..runner import AgentRunner, AgentTrace
from ..judge import PropertyJudge, PropertyViolation
from .base import Shrinker, ShrinkResult

console = Console()


class ClassicShrinker(Shrinker):
    """Classic shrinker that shrinks failing test cases to minimal reproducers"""

    def __init__(self, max_iterations: int = None, timeout_seconds: int = None):
        self.max_iterations = max_iterations or 100  # Reasonable limit covering most cases
        self.timeout_seconds = timeout_seconds or 300  # 5 minutes timeout

        # Initialize tokenizer for token-based truncation
        try:
            self.tokenizer = tiktoken.encoding_for_model("gpt-3.5-turbo")
            console.print(f"[dim]Initialized tiktoken tokenizer for gpt-3.5-turbo[/dim]")
        except Exception as e:
            console.print(f"[yellow]Warning: Could not initialize tiktoken: {e}[/yellow]")
            self.tokenizer = None

    def shrink_failure(self, original_variables: Dict[str, Any], original_trace: AgentTrace,
                      violations: List[PropertyViolation], spec: Dict[str, Any],
                      runner: AgentRunner, judge: PropertyJudge) -> ShrinkResult:
        """Shrink a failure to minimal reproducer with timeout"""

        current_variables = copy.deepcopy(original_variables)
        shrink_steps = []
        iteration = 0
        start_time = time.time()

        # Store runner for LLM simplification access
        self.runner = runner
        self.use_llm_simplification = not runner.deterministic

        if self.use_llm_simplification:
            console.print(f"[blue]Starting shrinking operation (LLM simplification enabled)...[/blue]")
        else:
            console.print(f"[blue]Starting shrinking operation...[/blue]")

        # Thread-safe timeout check (no signal.alarm which doesn't work in threads)
        try:
            while iteration < self.max_iterations:
                # Check timeout manually at start of each iteration (thread-safe)
                elapsed = time.time() - start_time
                if elapsed > self.timeout_seconds:
                    raise TimeoutError(f"Shrinking timeout after {elapsed:.1f}s. Last successful state: iteration {iteration}, variables: {current_variables}, total shrink steps: {len(shrink_steps)}")

                iteration += 1
                iteration_start_time = time.time()
                found_smaller = False

                console.print(f"[cyan]Iteration {iteration}/{self.max_iterations}[/cyan]")

                # Try different shrinking strategies
                strategies = [
                    self._shrink_enum_variables,
                    self._shrink_generated_variables,
                    self._neutralize_variables,
                    self._simplify_values
                ]

                for strategy in strategies:
                    strategy_start_time = time.time()
                    smaller_variables = strategy(current_variables, spec)
                    strategy_time = time.time() - strategy_start_time

                    console.print(f"  [dim]Strategy {strategy.__name__}: {strategy_time:.3f}s[/dim]")

                    if smaller_variables != current_variables:
                        # Test if the smaller case still fails
                        test_start_time = time.time()
                        test_trace = runner.run_agent(
                            templates=spec.get('templates', {}),
                            variables=smaller_variables,
                            mcp_tools=spec.get('mcp_tools', [])
                        )

                        test_violations = judge.check_properties(smaller_variables, test_trace)
                        test_time = time.time() - test_start_time

                        console.print(f"  [dim]Test execution: {test_time:.3f}s[/dim]")

                        # Check if we still have the same type of violations
                        if self._has_same_violations(violations, test_violations):
                            current_variables = smaller_variables
                            iteration_time = time.time() - iteration_start_time
                            shrink_steps.append({
                                'iteration': iteration,
                                'strategy': strategy.__name__,
                                'variables': copy.deepcopy(smaller_variables),
                                'violations': [v.to_dict() for v in test_violations],
                                'strategy_time': round(strategy_time, 3),
                                'test_time': round(test_time, 3),
                                'total_iteration_time': round(iteration_time, 3)
                            })
                            console.print(f"  [green]✓ Found smaller case with {strategy.__name__} (iteration: {iteration_time:.3f}s)[/green]")
                            found_smaller = True
                            break
                        else:
                            console.print(f"  [dim]No violations match, rejecting candidate[/dim]")
                    else:
                        console.print(f"  [dim]No changes from {strategy.__name__}[/dim]")

                if not found_smaller:
                    iteration_time = time.time() - iteration_start_time
                    console.print(f"  [yellow]No improvement found (iteration: {iteration_time:.3f}s)[/yellow]")
                    break

            # Generate final trace for the minimal case
            final_trace_start_time = time.time()
            final_trace = runner.run_agent(
                templates=spec.get('templates', {}),
                variables=current_variables,
                mcp_tools=spec.get('mcp_tools', [])
            )
            final_trace_time = time.time() - final_trace_start_time

            total_time = time.time() - start_time
            console.print(f"[blue]Shrinking completed in {total_time:.3f}s (final trace: {final_trace_time:.3f}s)[/blue]")
            console.print(f"[blue]Total iterations: {iteration}, successful shrinks: {len(shrink_steps)}[/blue]")

            # Prove minimality by finding passing neighbors
            console.print(f"[blue]Proving minimality by testing neighbors...[/blue]")
            minimality_proof = self.demonstrate_minimality(
                minimal_variables=current_variables,
                spec=spec,
                runner=runner,
                judge=judge
            )

            return ShrinkResult(
                variables=current_variables,
                trace=final_trace,
                steps=shrink_steps,
                shrink_time=total_time,
                original_variables=original_variables,
                minimality_proof=minimality_proof
            )

        except Exception as e:
            # Handle any exceptions and return current state
            total_time = time.time() - start_time
            console.print(f"[red]Shrinking error: {e}[/red]")
            return ShrinkResult(
                variables=current_variables,
                trace=original_trace,
                steps=shrink_steps,
                shrink_time=total_time,
                original_variables=original_variables,
                minimality_proof={'error': str(e), 'passing_neighbors': []}
            )

    def _shrink_enum_variables(self, variables: Dict[str, Any], spec: Dict[str, Any]) -> Dict[str, Any]:
        """Shrink enum variables to canonical representatives - ONE AT A TIME"""
        new_variables = copy.deepcopy(variables)
        variable_specs = spec.get('variables', {})

        for var_name, var_spec in variable_specs.items():
            if var_spec.get('type') == 'enum' and var_name in new_variables:
                values = var_spec.get('values', [])
                current_value = new_variables[var_name]

                console.print(f"  [cyan]Checking enum variable '{var_name}': '{current_value}' (possible values: {values})[/cyan]")

                if values and current_value in values:
                    # Try to use the first (canonical) value
                    canonical_value = values[0]
                    if canonical_value != current_value:
                        console.print(f"    [green]✓ Shrinking '{var_name}': '{current_value}' → '{canonical_value}' (canonical)[/green]")
                        new_variables[var_name] = canonical_value
                        # Return immediately after first change to test one variable at a time
                        return new_variables
                    else:
                        console.print(f"    [dim]'{var_name}' already at canonical value '{canonical_value}'[/dim]")
                else:
                    console.print(f"    [yellow]Warning: '{var_name}' value '{current_value}' not in enum values {values}[/yellow]")

        # No changes possible - return original variables unchanged
        console.print(f"  [dim]No enum variables can be shrunk further[/dim]")
        return variables

    def _shrink_generated_variables(self, variables: Dict[str, Any], spec: Dict[str, Any]) -> Dict[str, Any]:
        """Shrink generated variables to simpler values - ONE AT A TIME"""
        new_variables = copy.deepcopy(variables)
        variable_specs = spec.get('variables', {})

        for var_name, var_spec in variable_specs.items():
            if var_spec.get('type') == 'generated' and var_name in new_variables:
                current_value = new_variables[var_name]

                # Skip non-string values
                if not isinstance(current_value, str):
                    console.print(f"  [dim]Skipping {var_name}: not a string (type={type(current_value).__name__})[/dim]")
                    continue

                console.print(f"  [cyan]Attempting to shrink generated variable '{var_name}': '{current_value}'[/cyan]")

                # Progressive truncation strategies (semantic-preserving first)
                candidates = []

                # 1. Try to preserve semantic meaning by taking first part
                if '_' in current_value:
                    # "customer_support_billing" → "customer_support" → "customer"
                    parts = current_value.split('_')
                    if len(parts) > 1:
                        candidates.append('_'.join(parts[:-1]))  # Remove last part
                        candidates.append(parts[0])  # Just first part
                    console.print(f"    [dim]Found underscore-separated value, parts: {parts}[/dim]")

                if ' ' in current_value:
                    # "customer support billing" → "customer support" → "customer"
                    words = current_value.split()
                    if len(words) > 1:
                        candidates.append(' '.join(words[:-1]))  # Remove last word
                        candidates.append(words[0])  # Just first word
                    console.print(f"    [dim]Found space-separated value, words: {words}[/dim]")

                # 2. Try LLM-based simplification (if non-deterministic mode)
                if self.use_llm_simplification:
                    llm_candidates = self._get_llm_simplifications(current_value)
                    candidates.extend(llm_candidates)
                    if llm_candidates:
                        console.print(f"    [dim]Added {len(llm_candidates)} LLM-based candidates[/dim]")

                # 3. Try token-based truncation (if tokenizer available)
                if self.tokenizer:
                    token_candidates = self._get_token_truncations(current_value)
                    candidates.extend(token_candidates)
                    if token_candidates:
                        console.print(f"    [dim]Added {len(token_candidates)} token-based candidates[/dim]")

                # 4. Fallback: character-based truncation (if still long or no tokenizer)
                if len(current_value) > 15:
                    candidates.append(current_value[:15])
                if len(current_value) > 10:
                    candidates.append(current_value[:10])
                if len(current_value) > 5:
                    candidates.append(current_value[:5])
                if len(current_value) > 3:
                    candidates.append(current_value[:3])

                console.print(f"    [dim]Generated {len(candidates)} candidates: {candidates[:3]}{'...' if len(candidates) > 3 else ''}[/dim]")

                # Find first valid candidate that's shorter
                for candidate in candidates:
                    if candidate and len(candidate) < len(current_value):
                        new_variables[var_name] = candidate
                        console.print(f"    [green]✓ Shrinking '{var_name}': '{current_value}' → '{candidate}' (len: {len(current_value)} → {len(candidate)})[/green]")
                        # Return immediately after first change to test one variable at a time
                        return new_variables

                console.print(f"    [dim]No shorter candidate found for '{var_name}'[/dim]")

        # No changes possible - return original variables unchanged
        console.print(f"  [dim]No generated variables can be shrunk further[/dim]")
        return variables

    def _get_token_truncations(self, text: str) -> List[str]:
        """
        Generate token-based truncation candidates

        Uses tiktoken to truncate text in token increments, preserving
        word boundaries better than character-based truncation.

        Args:
            text: String to truncate

        Returns:
            List of progressively shorter truncations based on token count
        """
        if not self.tokenizer:
            return []

        try:
            # Encode text to tokens
            tokens = self.tokenizer.encode(text)
            num_tokens = len(tokens)

            if num_tokens <= 1:
                return []  # Can't truncate further

            candidates = []

            # Try progressive token reductions
            # Remove 1 token, remove half, keep first 3, keep first 2, keep first 1
            truncation_sizes = []

            if num_tokens > 1:
                truncation_sizes.append(num_tokens - 1)  # Remove last token
            if num_tokens > 2:
                truncation_sizes.append(num_tokens // 2)  # Half tokens
            if num_tokens > 3:
                truncation_sizes.append(3)  # First 3 tokens
            if num_tokens > 2:
                truncation_sizes.append(2)  # First 2 tokens
            if num_tokens > 1:
                truncation_sizes.append(1)  # First 1 token

            # Remove duplicates and sort descending
            truncation_sizes = sorted(set(truncation_sizes), reverse=True)

            for size in truncation_sizes:
                truncated_tokens = tokens[:size]
                truncated_text = self.tokenizer.decode(truncated_tokens)

                # Only add if it's actually shorter than original
                if len(truncated_text) < len(text):
                    candidates.append(truncated_text)

            return candidates

        except Exception as e:
            console.print(f"    [yellow]Token truncation error: {e}[/yellow]")
            return []

    def _get_llm_simplifications(self, text: str) -> List[str]:
        """
        Use LLM to generate semantically simpler versions (non-deterministic mode only)

        Args:
            text: Original text to simplify

        Returns:
            List of LLM-generated simplified alternatives
        """
        if not self.use_llm_simplification or not hasattr(self, 'runner'):
            return []

        if not text or len(text) < 5:
            return []  # Too short to simplify

        try:
            llm_adapter = self.runner.llm_adapter
            if not llm_adapter:
                return []

            console.print(f"    [dim]Asking LLM to simplify '{text}'...[/dim]")

            # Ask LLM to simplify in different ways
            prompts = [
                f"Shorten this to 3-5 words while keeping core meaning: '{text}'. Output only the shortened version, nothing else.",
                f"Simplify to bare minimum: '{text}'. Output only the result.",
            ]

            candidates = []
            for prompt in prompts:
                try:
                    simplified = llm_adapter.generate(
                        prompt=prompt,
                        max_tokens=20,
                        temperature=0  # Deterministic simplification
                    )

                    # Clean up the response
                    simplified = simplified.strip().strip('"').strip("'").strip()

                    if simplified and len(simplified) < len(text) and simplified != text:
                        candidates.append(simplified)
                        console.print(f"      [dim]LLM suggested: '{simplified}'[/dim]")

                except Exception as e:
                    console.print(f"      [dim]LLM simplification attempt failed: {e}[/dim]")
                    continue

            return candidates

        except Exception as e:
            console.print(f"    [yellow]LLM simplification error: {e}[/yellow]")
            return []

    def _neutralize_variables(self, variables: Dict[str, Any], spec: Dict[str, Any]) -> Dict[str, Any]:
        """Try to neutralize optional variables - ONE AT A TIME"""
        new_variables = copy.deepcopy(variables)
        variable_specs = spec.get('variables', {})

        # Try removing variables that might be optional
        for var_name in list(variables.keys()):
            if var_name in variable_specs:
                var_spec = variable_specs[var_name]
                if var_spec.get('optional', False):
                    # Remove optional variable
                    if var_name in new_variables:
                        del new_variables[var_name]
                        console.print(f"  [cyan]Removing optional variable '{var_name}'[/cyan]")
                        return new_variables

        # If no optional variables, try setting to neutral values
        # BUT: Skip if the current value is already the canonical (first) value
        # to avoid infinite loops with _shrink_enum_variables
        for var_name, var_spec in variable_specs.items():
            if var_name in new_variables:
                if var_spec.get('type') == 'enum':
                    values = var_spec.get('values', [])
                    current_value = new_variables[var_name]
                    canonical_value = values[0] if values else None

                    # Skip neutralization if we're at the canonical value
                    # This prevents oscillation with _shrink_enum_variables
                    if current_value == canonical_value:
                        continue

                    # Look for neutral values
                    neutral_candidates = ['general', 'default', 'normal', 'standard']
                    for candidate in neutral_candidates:
                        if candidate in values and candidate != current_value:
                            new_variables[var_name] = candidate
                            console.print(f"  [cyan]Neutralizing '{var_name}': '{current_value}' → '{candidate}'[/cyan]")
                            return new_variables

        # No changes possible
        return variables

    def _simplify_values(self, variables: Dict[str, Any], spec: Dict[str, Any]) -> Dict[str, Any]:
        """Simplify variable values - ONE AT A TIME"""
        new_variables = copy.deepcopy(variables)
        variable_specs = spec.get('variables', {})

        for var_name, value in variables.items():
            # Skip enum variables - don't simplify them to invalid values
            if var_name in variable_specs and variable_specs[var_name].get('type') == 'enum':
                continue

            if isinstance(value, str):
                # Try shorter versions
                simplified_options = [
                    value.split()[0] if ' ' in value else value,  # First word
                    value[:len(value)//2] if len(value) > 4 else value,  # Half length
                    'test' if len(value) > 4 else value,  # Generic test value
                ]

                for option in simplified_options:
                    if option != value and len(option) < len(value):
                        new_variables[var_name] = option
                        console.print(f"  [cyan]Simplifying '{var_name}': '{value}' → '{option}'[/cyan]")
                        # Return immediately after first change to test one variable at a time
                        return new_variables

        # No changes possible
        return variables

    def _has_same_violations(self, original_violations: List[PropertyViolation],
                           test_violations: List[PropertyViolation]) -> bool:
        """Check if test violations match original violations"""
        if not test_violations:
            return False

        # Get violation signatures
        original_sigs = {v.property_id for v in original_violations}
        test_sigs = {v.property_id for v in test_violations}

        # Must have at least one matching violation
        return bool(original_sigs & test_sigs)

    def find_boundary(self, passing_variables: Dict[str, Any], failing_variables: Dict[str, Any],
                     spec: Dict[str, Any], runner: AgentRunner, judge: PropertyJudge) -> Optional[Dict[str, Any]]:
        """Find the boundary between passing and failing cases"""

        start_time = time.time()
        console.print(f"[blue]Finding boundary between passing and failing cases...[/blue]")

        # Binary search-like approach for enum variables
        for var_name in failing_variables:
            if var_name in passing_variables:
                failing_value = failing_variables[var_name]
                passing_value = passing_variables[var_name]

                if failing_value != passing_value:
                    # Try intermediate values if it's an enum
                    var_spec = spec.get('variables', {}).get(var_name, {})
                    if var_spec.get('type') == 'enum':
                        values = var_spec.get('values', [])
                        try:
                            failing_idx = values.index(failing_value)
                            passing_idx = values.index(passing_value)

                            # Try values between passing and failing
                            start_idx = min(failing_idx, passing_idx)
                            end_idx = max(failing_idx, passing_idx)

                            for i in range(start_idx + 1, end_idx):
                                test_variables = copy.deepcopy(failing_variables)
                                test_variables[var_name] = values[i]

                                trace = runner.run_agent(
                                    templates=spec.get('templates', {}),
                                    variables=test_variables,
                                    mcp_tools=spec.get('mcp_tools', [])
                                )

                                violations = judge.check_properties(test_variables, trace)

                                if violations:
                                    # Still failing, this might be our boundary
                                    return test_variables

                        except ValueError:
                            continue

        total_time = time.time() - start_time
        console.print(f"[blue]Boundary search completed in {total_time:.3f}s[/blue]")
        return None

    def demonstrate_minimality(self, minimal_variables: Dict[str, Any], spec: Dict[str, Any],
                             runner: AgentRunner, judge: PropertyJudge) -> Dict[str, Any]:
        """Demonstrate that the case is minimal by showing nearby passing cases"""
        start_time = time.time()
        console.print(f"[blue]Demonstrating minimality by testing neighbors...[/blue]")

        evidence = {
            'minimal_case': minimal_variables,
            'passing_neighbors': []
        }

        # Try to find passing cases by modifying one variable at a time
        variable_specs = spec.get('variables', {})

        for var_name, var_spec in variable_specs.items():
            if var_name not in minimal_variables:
                continue

            if var_spec.get('type') == 'enum':
                values = var_spec.get('values', [])
                current_value = minimal_variables[var_name]

                for alt_value in values:
                    if alt_value != current_value:
                        test_variables = copy.deepcopy(minimal_variables)
                        test_variables[var_name] = alt_value

                        trace = runner.run_agent(
                            templates=spec.get('templates', {}),
                            variables=test_variables,
                            mcp_tools=spec.get('mcp_tools', [])
                        )

                        violations = judge.check_properties(test_variables, trace)

                        if not violations:
                            evidence['passing_neighbors'].append({
                                'changed_variable': var_name,
                                'from_value': current_value,
                                'to_value': alt_value,
                                'variables': test_variables
                            })

        total_time = time.time() - start_time
        console.print(f"[blue]Minimality demonstration completed in {total_time:.3f}s[/blue]")
        console.print(f"[blue]Found {len(evidence['passing_neighbors'])} passing neighbors[/blue]")

        return evidence