"""
Hypothesis-based Shrinker Implementation

Uses the Hypothesis library's sophisticated shrinking algorithms for
automatic test case minimization.
"""
from .shrinker import HypothesisShrinker
from .strategies import VariableStrategies, create_test_case_strategy

__all__ = ['HypothesisShrinker', 'VariableStrategies', 'create_test_case_strategy']
