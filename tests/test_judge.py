"""
Tests for the property judge
"""
import pytest
from src.judge import PropertyJudge, ProtocolChecker, PropertyViolation
from src.runner import AgentTrace


def test_conciseness_check():
    """Test conciseness property checking"""
    checker = ProtocolChecker()

    # Create trace with long response
    trace = AgentTrace()
    long_response = " ".join(["word"] * 150)  # 150 words
    trace.add_message('assistant', long_response)

    variables = {'behavior': 'be_concise'}
    property_spec = {'id': 'concise_check', 'type': 'protocol'}

    violation = checker.check_property(property_spec, variables, trace)

    assert violation is not None
    assert violation.property_id == 'concise_check'
    assert '150 words' in violation.evidence


def test_tool_citation_check():
    """Test tool citation property"""
    checker = ProtocolChecker()

    # Create trace with tool call but no citation
    trace = AgentTrace()
    trace.add_tool_call('database', {'query': 'test'}, {'result': 'data'})
    trace.add_message('assistant', 'Here is your information without citing the tool')

    variables = {}
    property_spec = {'id': 'tool_citation', 'type': 'protocol'}

    violation = checker.check_property(property_spec, variables, trace)

    assert violation is not None
    assert violation.property_id == 'tool_citation'
    assert 'database' in violation.evidence


def test_no_violation_when_tool_cited():
    """Test that no violation occurs when tool is properly cited"""
    checker = ProtocolChecker()

    # Create trace with tool call and proper citation
    trace = AgentTrace()
    trace.add_tool_call('database', {'query': 'test'}, {'result': 'data'})
    trace.add_message('assistant', 'I used the database tool to find your information')

    variables = {}
    property_spec = {'id': 'tool_citation', 'type': 'protocol'}

    violation = checker.check_property(property_spec, variables, trace)

    assert violation is None


def test_property_judge_integration():
    """Test full property judge with multiple requirements"""
    requirements = [
        {
            'id': 'concise_check',
            'type': 'protocol',
            'description': 'Response under 100 words when behavior is be_concise'
        },
        {
            'id': 'helpful_response',
            'type': 'domain',
            'description': 'Response must be helpful'
        }
    ]

    judge = PropertyJudge(requirements, deterministic=True)

    # Create failing trace
    trace = AgentTrace()
    trace.add_message('assistant', " ".join(["word"] * 150))  # Too long

    variables = {'behavior': 'be_concise'}

    violations = judge.check_properties(variables, trace)

    assert len(violations) == 2  # Both concise_check and helpful_response should fail
    violation_ids = {v.property_id for v in violations}
    assert 'concise_check' in violation_ids
    assert 'helpful_response' in violation_ids


def test_domain_property_rule_based():
    """Test domain property checking in deterministic mode"""
    requirements = [
        {
            'id': 'helpful_response',
            'type': 'domain',
            'description': 'Response must be helpful'
        }
    ]

    judge = PropertyJudge(requirements, deterministic=True)

    # Create unhelpful trace (no helpful language)
    trace = AgentTrace()
    trace.add_message('assistant', 'No. Go away. Bad request.')

    variables = {'task': 'billing'}

    violations = judge.check_properties(variables, trace)

    assert len(violations) >= 1  # Should find domain violation


if __name__ == '__main__':
    pytest.main([__file__])