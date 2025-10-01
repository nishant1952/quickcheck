"""
QuickCheck Shrinker Package

Provides two shrinker implementations for test case minimization:
- ClassicShrinker: Greedy, strategy-based shrinking with explicit control
- HypothesisShrinker: Sophisticated shrinking using Hypothesis library

Both implement the abstract Shrinker base class for pluggability.
"""

from .base import Shrinker, ShrinkResult
from .classic import ClassicShrinker
from .hypothesis_impl import HypothesisShrinker, VariableStrategies, create_test_case_strategy

__all__ = [
    # Base classes
    'Shrinker',
    'ShrinkResult',
    # Classic implementation
    'ClassicShrinker',
    # Hypothesis implementation
    'HypothesisShrinker',
    'VariableStrategies',
    'create_test_case_strategy'
]