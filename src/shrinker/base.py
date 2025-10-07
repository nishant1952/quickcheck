"""
Abstract base class for shrinker implementations

Defines the interface that all shrinker implementations must follow,
enabling pluggable shrinking strategies.
"""
from abc import ABC, abstractmethod
from typing import Dict, Any, List

from ..runner import AgentRunner, AgentTrace
from ..judge import PropertyJudge, PropertyViolation


class ShrinkResult:
    """
    Unified result of a shrinking operation

    Compatible with both classic and Hypothesis-based shrinkers.
    """

    def __init__(
        self,
        variables: Dict[str, Any],
        trace: AgentTrace,
        steps = None,  # Can be List[Dict] or int
        shrink_time: float = 0.0,
        original_variables: Dict[str, Any] = None,
        minimality_proof: Dict[str, Any] = None
    ):
        """
        Initialize shrink result

        Args:
            variables: The minimal variable set that reproduces the failure
            trace: The trace from running the minimal case
            steps: Shrinking steps - either List[Dict[str, Any]] (classic) or int (hypothesis)
            shrink_time: Total time spent shrinking
            original_variables: Original failing variables (for comparison)
            minimality_proof: Proof that this is minimal (passing neighbors evidence)
        """
        self.variables = variables
        self.trace = trace
        self.original_variables = original_variables
        self.shrink_time = shrink_time
        self.minimality_proof = minimality_proof or {}

        # Handle both step formats
        if isinstance(steps, int):
            self.shrink_steps = steps
            self.steps = []
        elif isinstance(steps, list):
            self.steps = steps
            self.shrink_steps = len(steps)
        else:
            self.steps = []
            self.shrink_steps = 0

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary format for serialization"""
        result = {
            'variables': self.variables,
            'trace': self.trace.to_dict() if hasattr(self.trace, 'to_dict') else str(self.trace),
            'shrink_metadata': {
                'shrink_steps': self.shrink_steps,
                'shrink_time': self.shrink_time,
            }
        }

        # Include detailed steps if available (classic shrinker)
        if self.steps:
            result['shrink_metadata']['steps'] = self.steps

        if self.original_variables:
            result['original_variables'] = self.original_variables
            result['shrink_metadata']['reduction_summary'] = self._calculate_reduction()

        # Include minimality proof if available
        if self.minimality_proof:
            result['minimality_proof'] = self.minimality_proof

        return result

    def _calculate_reduction(self) -> Dict[str, Any]:
        """Calculate reduction metrics from original to minimal case"""
        if not self.original_variables:
            return {}

        # Calculate various reduction metrics
        original_str_len = sum(
            len(str(v)) for v in self.original_variables.values()
        )
        minimal_str_len = sum(
            len(str(v)) for v in self.variables.values()
        )

        return {
            'original_total_length': original_str_len,
            'minimal_total_length': minimal_str_len,
            'length_reduction': original_str_len - minimal_str_len,
            'variables_changed': [
                var for var in self.original_variables
                if self.original_variables.get(var) != self.variables.get(var)
            ]
        }

    def __str__(self) -> str:
        """String representation of the shrink result"""
        return f"ShrinkResult(variables={self.variables}, steps={self.shrink_steps}, time={self.shrink_time:.2f}s)"

    def __repr__(self) -> str:
        return self.__str__()


class Shrinker(ABC):
    """
    Abstract base class for shrinker implementations

    All shrinker implementations must inherit from this class and
    implement the shrink_failure method.
    """

    @abstractmethod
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
            spec: Test specification containing variables, templates, etc.
            runner: Agent runner for executing test cases
            judge: Property judge for checking violations

        Returns:
            ShrinkResult containing the minimal failing case and metadata
        """
        pass