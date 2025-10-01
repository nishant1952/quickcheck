"""
Mock MCP (Model Context Protocol) server for deterministic testing
Provides predictable tool responses for QuickCheck runs
"""
from typing import Dict, Any, List, Optional
import json
import hashlib


class MockMCPServer:
    """Mock MCP server that provides deterministic responses"""

    def __init__(self, tool_configs: List[Dict[str, Any]], deterministic: bool = True, seed: int = 42):
        self.tool_configs = {config['name']: config for config in tool_configs}
        self.deterministic = deterministic
        self.seed = seed
        self.call_history = []

    def call_tool(self, tool_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        """Call a mock tool and return deterministic response"""
        call_record = {
            'tool': tool_name,
            'arguments': arguments,
            'timestamp': len(self.call_history)
        }

        if tool_name not in self.tool_configs:
            result = {
                'success': False,
                'error': f'Unknown tool: {tool_name}',
                'content': None
            }
        else:
            result = self._generate_response(tool_name, arguments)

        call_record['result'] = result
        self.call_history.append(call_record)

        return result

    def _generate_response(self, tool_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        """Generate deterministic response for tool call"""
        config = self.tool_configs[tool_name]

        if not config.get('mock', False):
            return {
                'success': False,
                'error': f'Tool {tool_name} not available in mock mode',
                'content': None
            }

        # Use predefined responses if available
        responses = config.get('responses', {})

        # Try to find a matching response based on arguments
        action = arguments.get('action', 'default')
        query = arguments.get('query', '')

        # First try to match by action
        if action in responses:
            content = responses[action]
        # Then try to match by query content (for task-specific responses)
        elif query:
            # Look for task keywords in the query
            query_lower = query.lower()
            if 'billing' in query_lower and 'billing' in responses:
                content = responses['billing']
            elif 'account' in query_lower and 'account' in responses:
                content = responses['account']
            elif 'technical' in query_lower and 'technical_issue' in responses:
                content = responses['technical_issue']
            else:
                content = responses.get('query', responses.get('default', f'Mock response from {tool_name}'))
        else:
            content = responses.get('default', f'Mock response from {tool_name}')

        # Add deterministic variation based on arguments
        if self.deterministic:
            arg_hash = self._hash_arguments(arguments)
            if isinstance(content, dict):
                # For structured data, add the hash as an ID field
                content = content.copy()
                content['response_id'] = arg_hash[:8]
            else:
                # For string content, append the hash
                content = f"{content} (id: {arg_hash[:8]})"

        return {
            'success': True,
            'error': None,
            'content': content
        }

    def _hash_arguments(self, arguments: Dict[str, Any]) -> str:
        """Create deterministic hash of arguments"""
        sorted_args = json.dumps(arguments, sort_keys=True)
        return hashlib.md5(f"{sorted_args}_{self.seed}".encode()).hexdigest()

    def get_call_history(self) -> List[Dict[str, Any]]:
        """Get history of all tool calls"""
        return self.call_history.copy()

    def reset_history(self):
        """Clear call history"""
        self.call_history = []

    def get_available_tools(self) -> List[str]:
        """Get list of available tool names"""
        return list(self.tool_configs.keys())


class MCPAdapter:
    """Adapter to interface with MCP servers (mock or real)"""

    def __init__(self, mcp_configs: List[Dict[str, Any]], deterministic: bool = True, seed: int = 42):
        self.deterministic = deterministic
        self.seed = seed

        if deterministic or any(config.get('mock', False) for config in mcp_configs):
            self.server = MockMCPServer(mcp_configs, deterministic, seed)
            self.mode = 'mock'
        else:
            # In a real implementation, this would connect to actual MCP servers
            # For now, we always use MockMCPServer (real MCP integration not yet implemented)
            self.server = MockMCPServer(mcp_configs, deterministic, seed)
            self.mode = 'mock'  # Changed from 'real' to 'mock' since we're using MockMCPServer

    def call_tool(self, tool_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        """Call a tool through the MCP interface"""
        return self.server.call_tool(tool_name, arguments)

    def get_available_tools(self) -> List[str]:
        """Get list of available tools"""
        return self.server.get_available_tools()

    def get_tool_calls(self) -> List[Dict[str, Any]]:
        """Get history of tool calls for this session"""
        return self.server.get_call_history()

    def reset_session(self):
        """Reset the MCP session"""
        self.server.reset_history()


# Predefined tool configurations for common use cases
COMMON_TOOLS = {
    'database': {
        'name': 'database',
        'mock': True,
        'responses': {
            'query': 'Found 3 matching records',
            'insert': 'Record inserted with ID 12345',
            'update': 'Record updated successfully',
            'delete': 'Record deleted successfully',
            'default': 'Database operation completed'
        }
    },
    'web_search': {
        'name': 'web_search',
        'mock': True,
        'responses': {
            'search': 'Found relevant information about the query',
            'default': 'Web search completed'
        }
    },
    'file_system': {
        'name': 'file_system',
        'mock': True,
        'responses': {
            'read': 'File contents: sample data',
            'write': 'File written successfully',
            'list': 'Files: document1.txt, document2.txt',
            'default': 'File operation completed'
        }
    },
    'email': {
        'name': 'email',
        'mock': True,
        'responses': {
            'send': 'Email sent successfully',
            'read': 'You have 5 new messages',
            'default': 'Email operation completed'
        }
    }
}