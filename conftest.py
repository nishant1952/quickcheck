"""
Pytest configuration and fixtures for QuickCheck tests
"""
import pytest
import os
from pathlib import Path


@pytest.fixture(scope="session")
def test_data_dir():
    """Fixture providing test data directory"""
    return Path(__file__).parent / "tests" / "data"


@pytest.fixture(scope="session")
def config_dir():
    """Fixture providing config directory"""
    return Path(__file__).parent / "config"


@pytest.fixture(scope="function")
def temp_output_dir(tmp_path):
    """Fixture providing temporary output directory"""
    output_dir = tmp_path / "output"
    output_dir.mkdir()
    return output_dir


@pytest.fixture(scope="function")
def mock_env_vars():
    """Fixture for setting mock environment variables"""
    original_env = os.environ.copy()

    # Set test environment variables
    os.environ['OPENAI_API_KEY'] = 'test-key-for-testing'

    yield

    # Restore original environment
    os.environ.clear()
    os.environ.update(original_env)


@pytest.fixture
def sample_spec():
    """Sample QuickCheck specification for testing"""
    return {
        'templates': {
            'system': 'You are a {{role}} assistant. Always {{behavior}}.',
            'user': 'Help me with {{task}}: {{context}}'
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
                'values': ['billing', 'account', 'technical_issue']
            },
            'context': {
                'type': 'generated',
                'generator': 'stub',
                'template': 'simple context about {{task}}'
            }
        },
        'mcp_tools': [
            {
                'name': 'database',
                'mock': True
            }
        ],
        'requirements': [
            {
                'id': 'concise_check',
                'type': 'protocol',
                'description': 'Response under 100 words when behavior is be_concise'
            },
            {
                'id': 'tool_citation',
                'type': 'protocol',
                'description': 'Must cite tool name if used'
            }
        ],
        'execution': {
            'model': 'gpt-4o-mini',
            'temperature': 0,
            'deterministic': True,
            'seed': 42,
            'max_tokens': 1024
        }
    }


@pytest.fixture
def sample_variables():
    """Sample test case variables"""
    return {
        'role': 'technical',
        'behavior': 'be_concise',
        'task': 'billing',
        'context': 'simple context about billing_123'
    }