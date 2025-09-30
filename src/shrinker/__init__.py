"""
QuickCheck Hypothesis-based Shrinker Package

This package provides property-based test case shrinking using the Hypothesis library.
It replaces the custom shrinking implementation with Hypothesis's battle-tested
shrinking algorithms.
"""

from .core import HypothesisShrinker
from .strategies import VariableStrategies, create_test_case_strategy
from .base import Shrinker, ShrinkResult

__all__ = ['HypothesisShrinker', 'VariableStrategies', 'create_test_case_strategy', 'Shrinker', 'ShrinkResult']