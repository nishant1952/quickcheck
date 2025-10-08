"""
MCP (Model Context Protocol) mock server and adapter for deterministic testing.

Provides simplified MCP tool interface with mock responses for property-based testing.
"""
from .mock import MCPAdapter

__all__ = [
    'MCPAdapter'
]
