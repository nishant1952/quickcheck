"""
QuickCheck for LLM Agents - Core Package

Property-based testing framework for LLM agents with automatic test case generation,
property validation, failure shrinking, and comprehensive reporting.
"""
from .generator import VariableGenerator
from .runner import AgentRunner, AgentTrace
from .judge import PropertyJudge, PropertyViolation
from .reporter import FailureReporter

__all__ = [
    'VariableGenerator',
    'AgentRunner',
    'AgentTrace',
    'PropertyJudge',
    'PropertyViolation',
    'FailureReporter'
]
