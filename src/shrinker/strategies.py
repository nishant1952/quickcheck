"""
Hypothesis strategies for generating and shrinking test variables

This module defines how different variable types are generated and shrunk
using Hypothesis's strategy system.
"""
from typing import Dict, Any, List
import hypothesis.strategies as st


class VariableStrategies:
    """Factory for creating Hypothesis strategies for different variable types"""

    @staticmethod
    def enum_strategy(values: List[str]) -> st.SearchStrategy:
        """
        Create strategy for enum variables that shrinks towards the first value

        Args:
            values: List of possible enum values

        Returns:
            Strategy that generates enum values, shrinking towards values[0]
        """
        if not values:
            return st.nothing()

        # Hypothesis automatically shrinks sampled_from towards earlier elements
        return st.sampled_from(values)

    @staticmethod
    def generated_strategy(template: str = None) -> st.SearchStrategy:
        """
        Create strategy for generated/contextual variables

        Args:
            template: Template string for guidance (currently unused)

        Returns:
            Strategy that generates contextual strings with good shrinking
        """
        # Define minimal contexts that shrink well
        minimal_contexts = [
            "test",           # Shrinks to this first (shortest, most generic)
            "minimal",
            "simple",
            "basic",
            "general"
        ]

        # More complex contexts for realistic testing
        complex_contexts = [
            "billing_123",
            "account_456",
            "technical_issue_789",
            "simple context about billing",
            "basic account information",
            "minimal test case scenario"
        ]

        # Combine strategies: prefer minimal contexts (better shrinking)
        return st.one_of(
            st.sampled_from(minimal_contexts),      # 70% chance
            st.sampled_from(complex_contexts)       # 30% chance
        ).filter(lambda x: len(x) > 0)

    @classmethod
    def create_variables_strategy(cls, variable_specs: Dict[str, Any]) -> st.SearchStrategy:
        """
        Create composite strategy for all variables in a test case

        Args:
            variable_specs: Dictionary defining variable types and constraints

        Returns:
            Strategy that generates complete variable dictionaries
        """
        if not variable_specs:
            return st.fixed({})

        strategies = {}

        for var_name, spec in variable_specs.items():
            var_type = spec.get('type', 'unknown')

            if var_type == 'enum':
                values = spec.get('values', [])
                strategies[var_name] = cls.enum_strategy(values)

            elif var_type == 'generated':
                template = spec.get('template')
                strategies[var_name] = cls.generated_strategy(template)

            else:
                # Fallback for unknown types - generate simple strings
                strategies[var_name] = st.text(
                    alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd', 'Pc')),
                    min_size=1,
                    max_size=20
                ).filter(lambda x: x.strip())

        # Use st.builds to create dictionaries with proper shrinking
        return st.builds(dict, **strategies)


def create_test_case_strategy(spec: Dict[str, Any]) -> st.SearchStrategy:
    """
    Create a complete test case strategy from a QuickCheck spec

    Args:
        spec: QuickCheck specification dictionary

    Returns:
        Strategy that generates variable dictionaries for test cases
    """
    variable_specs = spec.get('variables', {})
    return VariableStrategies.create_variables_strategy(variable_specs)


# Utility strategies for advanced shrinking scenarios
@st.composite
def bounded_string(draw, min_size: int = 1, max_size: int = 50,
                   prefer_short: bool = True) -> str:
    """
    Generate strings with bias towards shorter values for better shrinking

    Args:
        draw: Hypothesis draw function
        min_size: Minimum string length
        max_size: Maximum string length
        prefer_short: Whether to bias towards shorter strings

    Returns:
        Generated string
    """
    if prefer_short:
        # Bias towards shorter strings (better for shrinking)
        size = draw(st.integers(min_value=min_size, max_value=max_size))
        # Apply bias: 70% chance of choosing from lower half of range
        if draw(st.booleans(p=0.7)):
            size = min(size, (min_size + max_size) // 2)
    else:
        size = draw(st.integers(min_value=min_size, max_value=max_size))

    return draw(st.text(
        alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd')),
        min_size=size,
        max_size=size
    ).filter(lambda x: x.strip()))