"""
Tests for the variable generator
"""
import pytest
from src.generator import VariableGenerator


def test_enum_generation():
    """Test enum variable generation"""
    spec = {
        'role': {
            'type': 'enum',
            'values': ['customer_support', 'technical', 'general']
        }
    }

    generator = VariableGenerator(spec, deterministic=True, seed=42)
    cases = generator.generate_cases(10)

    assert len(cases) == 10
    for case in cases:
        assert 'role' in case
        assert case['role'] in ['customer_support', 'technical', 'general']


def test_generated_variables():
    """Test generated variable creation"""
    spec = {
        'context': {
            'type': 'generated',
            'generator': 'stub',
            'template': 'context about {{task}}'
        },
        'task': {
            'type': 'enum',
            'values': ['billing', 'support']
        }
    }

    generator = VariableGenerator(spec, deterministic=True, seed=42)
    case = generator._generate_single_case()

    assert 'context' in case
    assert 'task' in case
    assert case['task'] in ['billing', 'support']
    assert 'context about' in case['context']


def test_deterministic_generation():
    """Test deterministic behavior"""
    spec = {
        'role': {
            'type': 'enum',
            'values': ['a', 'b', 'c']
        }
    }

    gen1 = VariableGenerator(spec, deterministic=True, seed=42)
    gen2 = VariableGenerator(spec, deterministic=True, seed=42)

    cases1 = gen1.generate_cases(5)
    cases2 = gen2.generate_cases(5)

    assert cases1 == cases2


def test_cartesian_generation():
    """Test cartesian product generation"""
    spec = {
        'role': {
            'type': 'enum',
            'values': ['a', 'b']
        },
        'behavior': {
            'type': 'enum',
            'values': ['x', 'y']
        }
    }

    generator = VariableGenerator(spec, deterministic=True)
    cases = generator.generate_cartesian_cases()

    assert len(cases) == 4
    expected_combinations = [
        {'role': 'a', 'behavior': 'x'},
        {'role': 'a', 'behavior': 'y'},
        {'role': 'b', 'behavior': 'x'},
        {'role': 'b', 'behavior': 'y'}
    ]

    for expected in expected_combinations:
        assert any(all(case[k] == v for k, v in expected.items()) for case in cases)


if __name__ == '__main__':
    pytest.main([__file__])