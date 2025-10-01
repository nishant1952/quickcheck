"""
Hypothesis-based test case shrinker

Replaces the custom shrinking implementation with Hypothesis's proven
shrinking algorithms for better minimal example finding.
"""
import time
import copy
from typing import Dict, Any, List, Optional, Callable
from contextlib import contextmanager

from hypothesis import strategies as st, given, settings, Verbosity
from hypothesis.errors import NoSuchExample
from rich.console import Console

from .strategies import create_test_case_strategy
from ..base import Shrinker, ShrinkResult
from ...runner import AgentRunner, AgentTrace
from ...judge import PropertyJudge, PropertyViolation

console = Console()


class HypothesisShrinker(Shrinker):
    """
    Hypothesis-powered test case shrinker

    Uses Hypothesis's sophisticated shrinking algorithms to find minimal
    failing test cases. This is much more effective than custom shrinking
    strategies.
    """

    def __init__(
        self,
        max_examples: int = 50,
        timeout_seconds: int = 30,
        verbosity: Verbosity = Verbosity.quiet
    ):
        """
        Initialize the Hypothesis shrinker

        Args:
            max_examples: Maximum number of examples to try during shrinking
            timeout_seconds: Timeout for the entire shrinking operation
            verbosity: Hypothesis verbosity level
        """
        self.max_examples = max_examples
        self.timeout_seconds = timeout_seconds
        self.verbosity = verbosity

        # State for the current shrinking operation
        self._current_spec = None
        self._current_runner = None
        self._current_judge = None
        self._target_violations = None
        self._shrink_stats = {
            'attempts': 0,
            'successes': 0,
            'start_time': 0
        }
        self._shrink_history = []  # Track detailed shrinking steps

    def shrink_failure(
        self,
        original_variables: Dict[str, Any],
        original_trace: AgentTrace,
        violations: List[PropertyViolation],
        spec: Dict[str, Any],
        runner: AgentRunner,
        judge: PropertyJudge
    ) -> ShrinkResult:
        """
        Shrink a failing test case to its minimal form

        Args:
            original_variables: The original failing variable assignment
            original_trace: Trace from the original failure
            violations: Property violations found in the original case
            spec: Test specification
            runner: Agent runner for executing test cases
            judge: Property judge for checking violations

        Returns:
            ShrinkResult containing the minimal failing case
        """
        console.print(f"[blue]Starting Hypothesis-based shrinking...[/blue]")
        start_time = time.time()

        # Set up shrinking context
        self._current_spec = spec
        self._current_runner = runner
        self._current_judge = judge
        self._target_violations = {v.property_id for v in violations}
        self._shrink_stats = {
            'attempts': 0,
            'successes': 0,
            'start_time': start_time
        }
        self._shrink_history = []  # Reset history for this shrinking operation

        # Create the strategy for generating variables
        strategy = create_test_case_strategy(spec)

        # Try to find a minimal example using Hypothesis
        try:
            with self._timeout_context():
                minimal_variables = self._find_minimal_example(
                    strategy, original_variables
                )

            # Generate final trace for the minimal case
            console.print(f"[green]Found minimal case: {minimal_variables}[/green]")
            final_trace = runner.run_agent(
                templates=spec.get('templates', {}),
                variables=minimal_variables,
                mcp_tools=spec.get('mcp_tools', [])
            )

            shrink_time = time.time() - start_time
            console.print(
                f"[blue]Hypothesis shrinking completed in {shrink_time:.3f}s[/blue]"
            )
            console.print(
                f"[blue]Tried {self._shrink_stats['attempts']} examples, "
                f"{self._shrink_stats['successes']} reproduced the failure[/blue]"
            )

            return ShrinkResult(
                variables=minimal_variables,
                trace=final_trace,
                steps=self._shrink_history,  # Return detailed history instead of count
                shrink_time=shrink_time,
                original_variables=original_variables
            )

        except NoSuchExample:
            # Hypothesis couldn't find a minimal example
            console.print(f"[yellow]No minimal example found, returning original[/yellow]")
            shrink_time = time.time() - start_time
            return ShrinkResult(
                variables=original_variables,
                trace=original_trace,
                steps=self._shrink_history,  # Return history even if no example found
                shrink_time=shrink_time,
                original_variables=original_variables
            )

        except TimeoutError as e:
            console.print(f"[yellow]Shrinking timed out: {e}[/yellow]")
            # Return the best result we found so far
            shrink_time = time.time() - start_time
            return ShrinkResult(
                variables=original_variables,
                trace=original_trace,
                steps=self._shrink_history,  # Return partial history on timeout
                shrink_time=shrink_time,
                original_variables=original_variables
            )

    def _find_minimal_example(
        self,
        strategy: st.SearchStrategy,
        seed_example: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Use Hypothesis to find the minimal failing example

        Args:
            strategy: Hypothesis strategy for generating variables
            seed_example: Starting point for shrinking

        Returns:
            Minimal variable assignment that still fails
        """
        minimal_found = seed_example

        @given(strategy)
        @settings(
            max_examples=self.max_examples,
            verbosity=self.verbosity,
            deadline=None,  # Disable individual test deadlines
            suppress_health_check=[
                # We're intentionally looking for failures
                # so normal health checks don't apply
            ]
        )
        def find_failure(variables: Dict[str, Any]):
            """
            Hypothesis test function that fails when we find our target violation

            This works by having Hypothesis try to make this function pass,
            which means it will shrink towards the minimal failing case.
            """
            nonlocal minimal_found

            self._shrink_stats['attempts'] += 1

            # Check timeout (thread-safe)
            elapsed = time.time() - self._shrink_stats['start_time']
            if elapsed > self.timeout_seconds:
                raise TimeoutError(
                    f"Hypothesis shrinking timed out after {elapsed:.1f}s. "
                    f"Tried {self._shrink_stats['attempts']} examples."
                )

            # Quick check if this looks promising
            if not self._is_plausible_candidate(variables, seed_example):
                return  # Skip obviously unrelated cases

            # Run the test case
            try:
                trace = self._current_runner.run_agent(
                    templates=self._current_spec.get('templates', {}),
                    variables=variables,
                    mcp_tools=self._current_spec.get('mcp_tools', [])
                )

                violations = self._current_judge.check_properties(variables, trace)
                violation_ids = {v.property_id for v in violations}

                # Check if we have the target violations
                if self._target_violations & violation_ids:
                    self._shrink_stats['successes'] += 1

                    # Record this successful shrink step with details
                    self._shrink_history.append({
                        'step': self._shrink_stats['successes'],
                        'variables': copy.deepcopy(variables),
                        'violations': [
                            {'property_id': v.property_id, 'description': v.description}
                            for v in violations
                        ],
                        'total_attempts_so_far': self._shrink_stats['attempts'],
                        'elapsed_time': round(time.time() - self._shrink_stats['start_time'], 3)
                    })

                    minimal_found = copy.deepcopy(variables)

                    # Progress indicator - less frequent
                    if self._shrink_stats['attempts'] % 20 == 0:
                        elapsed = time.time() - self._shrink_stats['start_time']
                        console.print(
                            f"[dim]  Progress: {self._shrink_stats['attempts']} attempts, "
                            f"{self._shrink_stats['successes']} successful ({elapsed:.1f}s)[/dim]"
                        )

                    # This will cause Hypothesis to continue shrinking
                    # because we want the function to "fail" (find violations)
                    assert False, "Found target violation - continue shrinking"

            except Exception as e:
                # Test execution failed - skip this example
                if "Found target violation" not in str(e):
                    console.print(f"[dim]  Test execution failed: {e}[/dim]")
                return

        try:
            # Run the Hypothesis test - it will raise an assertion error
            # when it finds examples that reproduce our target violation
            find_failure()
        except AssertionError:
            # This is expected - Hypothesis found failing examples
            pass

        return minimal_found

    def _is_plausible_candidate(
        self,
        candidate: Dict[str, Any],
        seed: Dict[str, Any]
    ) -> bool:
        """
        Quick heuristic to filter obviously unrelated test cases

        Args:
            candidate: Candidate variable assignment
            seed: Original failing case

        Returns:
            True if the candidate might reproduce the failure
        """
        # Basic sanity checks
        if not candidate or not isinstance(candidate, dict):
            return False

        # Must have the same variable names
        if set(candidate.keys()) != set(seed.keys()):
            return False

        # For enum variables, if they're completely different from seed,
        # less likely to reproduce the same failure type
        enum_vars = []
        for var_name in candidate:
            var_spec = self._current_spec.get('variables', {}).get(var_name, {})
            if var_spec.get('type') == 'enum':
                enum_vars.append(var_name)

        # Allow if at least some enum variables match or are reasonable
        if enum_vars:
            matching_enums = sum(
                1 for var in enum_vars
                if candidate[var] == seed[var]
            )
            # At least 50% of enum variables should be the same or it should
            # be a very simple case
            if matching_enums < len(enum_vars) * 0.5 and len(str(candidate)) > 50:
                return False

        return True

    @contextmanager
    def _timeout_context(self):
        """
        Context manager for timeout handling (thread-safe version)

        Timeout is now checked manually in find_failure() on each attempt,
        so this context manager just yields without signal handling.
        """
        try:
            yield
        finally:
            pass  # No signal cleanup needed