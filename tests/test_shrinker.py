"""
Tests for the test case shrinker
"""
import pytest
from src.shrinker import TestShrinker
from src.judge import PropertyJudge, PropertyViolation
from src.runner import AgentRunner, AgentTrace
from src.generator import VariableGenerator


def create_mock_runner():
    """Create a mock runner for testing"""
    class MockRunner:
        def run_agent(self, templates, variables, mcp_tools):
            trace = AgentTrace()
            # Simulate response based on variables
            if variables.get('behavior') == 'be_concise':
                # Always return long response to trigger violation
                response = " ".join(["word"] * 150)
            else:
                response = "short response"

            trace.add_message('assistant', response)
            return trace

    return MockRunner()


def create_mock_judge():
    """Create a mock judge for testing"""
    requirements = [
        {
            'id': 'concise_check',
            'type': 'protocol',
            'description': 'Response under 100 words when behavior is be_concise'
        }
    ]
    return PropertyJudge(requirements, deterministic=True)


def test_enum_shrinking():
    """Test shrinking of enum variables"""
    spec = {
        'variables': {
            'role': {
                'type': 'enum',
                'values': ['customer_support', 'technical', 'general']
            },
            'behavior': {
                'type': 'enum',
                'values': ['be_concise', 'be_detailed']
            }
        }
    }

    shrinker = TestShrinker()
    original_variables = {'role': 'technical', 'behavior': 'be_concise'}

    shrunk = shrinker._shrink_enum_variables(original_variables, spec)

    # Should prefer canonical (first) values
    assert shrunk['role'] == 'customer_support'  # First value
    assert shrunk['behavior'] == 'be_concise'  # Keep if same violation


def test_generated_variable_shrinking():
    """Test shrinking of generated variables"""
    spec = {
        'variables': {
            'context': {
                'type': 'generated',
                'generator': 'stub',
                'template': 'context about {{task}}'
            }
        }
    }

    shrinker = TestShrinker()
    original_variables = {'context': 'very long detailed context about billing issues'}

    shrunk = shrinker._shrink_generated_variables(original_variables, spec)

    # Should be shorter
    assert len(shrunk['context']) < len(original_variables['context'])


def test_full_shrinking_integration():
    """Test full shrinking process"""
    spec = {
        'templates': {
            'system': 'You are a {{role}} assistant.',
            'user': 'Help with {{task}}'
        },
        'variables': {
            'role': {
                'type': 'enum',
                'values': ['customer_support', 'technical', 'general']
            },
            'behavior': {
                'type': 'enum',
                'values': ['be_concise', 'be_detailed']
            },
            'task': {
                'type': 'enum',
                'values': ['billing', 'account']
            }
        },
        'mcp_tools': []
    }

    original_variables = {
        'role': 'technical',
        'behavior': 'be_concise',
        'task': 'account'
    }

    # Create original trace with violation
    original_trace = AgentTrace()
    original_trace.add_message('assistant', " ".join(["word"] * 150))

    violations = [
        PropertyViolation('concise_check', 'Too long', 'Response has 150 words')
    ]

    runner = create_mock_runner()
    judge = create_mock_judge()
    shrinker = TestShrinker(max_iterations=5)

    result = shrinker.shrink_failure(
        original_variables, original_trace, violations, spec, runner, judge
    )

    # Should have shrunk to canonical values
    assert result.variables['role'] == 'customer_support'
    assert result.variables['behavior'] == 'be_concise'  # Must keep to preserve violation
    assert len(result.steps) > 0  # Should have shrinking steps


def test_violation_preservation():
    """Test that shrinking preserves the same violations"""
    original_violations = [
        PropertyViolation('concise_check', 'Too long', 'Evidence 1'),
        PropertyViolation('helpful', 'Not helpful', 'Evidence 2')
    ]

    test_violations = [
        PropertyViolation('concise_check', 'Too long', 'Different evidence'),
        PropertyViolation('other_check', 'Other issue', 'Evidence 3')
    ]

    shrinker = TestShrinker()

    # Should match because both have 'concise_check'
    assert shrinker._has_same_violations(original_violations, test_violations)

    # Should not match with empty violations
    assert not shrinker._has_same_violations(original_violations, [])


if __name__ == '__main__':
    pytest.main([__file__])