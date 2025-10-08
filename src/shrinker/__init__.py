"""
QuickCheck Shrinker Package

Provides deterministic test case minimization through greedy shrinking strategies.
"""

from .base import Shrinker, ShrinkResult
from .classic import ClassicShrinker

__all__ = [
    'Shrinker',
    'ShrinkResult',
    'ClassicShrinker',
]