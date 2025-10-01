"""
Classic Test Case Shrinker

Finds minimal failing examples using systematic shrinking strategies.
Implements greedy, strategy-based shrinking with explicit control over
reduction methods.
"""
import copy
import time
import signal
from typing import Dict, Any, List, Optional
from rich.console import Console
from ..runner import AgentRunner, AgentTrace
from ..judge import PropertyJudge, PropertyViolation
from .base import Shrinker, ShrinkResult

console = Console()


class ClassicShrinker(Shrinker):
    """Classic shrinker that shrinks failing test cases to minimal reproducers"""

    def __init__(self, max_iterations: int = 10, timeout_seconds: int = 30):
        self.max_iterations = max_iterations
        self.timeout_seconds = timeout_seconds

    def shrink_failure(self, original_variables: Dict[str, Any], original_trace: AgentTrace,
                      violations: List[PropertyViolation], spec: Dict[str, Any],
                      runner: AgentRunner, judge: PropertyJudge) -> ShrinkResult:
        """Shrink a failure to minimal reproducer with timeout"""

        current_variables = copy.deepcopy(original_variables)
        shrink_steps = []
        iteration = 0
        start_time = time.time()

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

            return ShrinkResult(
                variables=current_variables,
                trace=final_trace,
                steps=shrink_steps,
                shrink_time=total_time,
                original_variables=original_variables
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
                original_variables=original_variables
            )

    def _shrink_enum_variables(self, variables: Dict[str, Any], spec: Dict[str, Any]) -> Dict[str, Any]:
        """Shrink enum variables to canonical representatives"""
        new_variables = copy.deepcopy(variables)
        variable_specs = spec.get('variables', {})

        for var_name, var_spec in variable_specs.items():
            if var_spec.get('type') == 'enum' and var_name in new_variables:
                values = var_spec.get('values', [])
                current_value = new_variables[var_name]

                if values and current_value in values:
                    # Try to use the first (canonical) value
                    canonical_value = values[0]
                    if canonical_value != current_value:
                        new_variables[var_name] = canonical_value

        return new_variables

    def _shrink_generated_variables(self, variables: Dict[str, Any], spec: Dict[str, Any]) -> Dict[str, Any]:
        """Shrink generated variables to simpler values"""
        new_variables = copy.deepcopy(variables)
        variable_specs = spec.get('variables', {})

        for var_name, var_spec in variable_specs.items():
            if var_spec.get('type') == 'generated' and var_name in new_variables:
                current_value = new_variables[var_name]

                # Try simpler values
                simplified_values = [
                    'minimal',
                    'simple',
                    'basic',
                    'test',
                    current_value.split('_')[0] if '_' in current_value else current_value[:10]
                ]

                for simple_value in simplified_values:
                    if simple_value != current_value and len(simple_value) < len(current_value):
                        new_variables[var_name] = simple_value
                        break

        return new_variables

    def _neutralize_variables(self, variables: Dict[str, Any], spec: Dict[str, Any]) -> Dict[str, Any]:
        """Try to neutralize optional variables"""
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
                        break

        # If no optional variables, try setting to neutral values
        if new_variables == variables:
            for var_name, var_spec in variable_specs.items():
                if var_name in new_variables:
                    if var_spec.get('type') == 'enum':
                        values = var_spec.get('values', [])
                        # Look for neutral values
                        neutral_candidates = ['general', 'default', 'normal', 'standard']
                        for candidate in neutral_candidates:
                            if candidate in values and new_variables[var_name] != candidate:
                                new_variables[var_name] = candidate
                                break

        return new_variables

    def _simplify_values(self, variables: Dict[str, Any], spec: Dict[str, Any]) -> Dict[str, Any]:
        """Simplify variable values"""
        new_variables = copy.deepcopy(variables)

        for var_name, value in variables.items():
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
                        break

        return new_variables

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