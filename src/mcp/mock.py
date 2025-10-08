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

    def call_tool(self, tool_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        """Call a mock tool and return deterministic response"""
        if tool_name not in self.tool_configs:
            result = {
                'success': False,
                'error': f'Unknown tool: {tool_name}',
                'content': None
            }
        else:
            result = self._generate_response(tool_name, arguments)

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

        # Special handling for order_lookup tool
        if tool_name == 'order_lookup':
            # Try to extract order_id from different argument formats
            order_id = arguments.get('order_id')

            # If not found, try to extract from query parameter
            if order_id is None:
                query = arguments.get('query', '')
                # Try to extract number from query string
                import re
                match = re.search(r'\b(\d{1,4})\b', str(query))
                if match:
                    order_id = int(match.group(1))

            # If still not found, try action parameter
            if order_id is None:
                action = arguments.get('action', '')
                match = re.search(r'\b(\d{1,4})\b', str(action))
                if match:
                    order_id = int(match.group(1))

            if order_id is None:
                return {
                    'success': False,
                    'error': 'order_id is required (provide as order_id parameter or in query/action text)',
                    'content': None
                }

            # Validate order_id range
            if not isinstance(order_id, int) or order_id < 1 or order_id > 1000:
                return {
                    'success': False,
                    'error': f'order_id must be an integer between 1 and 1000, got: {order_id}',
                    'content': None
                }

            return self._generate_order_response(order_id)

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

    def _generate_order_response(self, order_id: int) -> Dict[str, Any]:
        """Generate deterministic order status based on order_id (1-1000)"""
        if not isinstance(order_id, int) or order_id < 1 or order_id > 1000:
            return {
                'success': False,
                'error': f'Invalid order_id: {order_id}. Must be between 1 and 1000.',
                'content': None
            }

        # Deterministic mapping based on order_id ranges
        # Different ranges produce different order statuses
        if order_id <= 100:
            status = 'delivered'
            delivery_date = '2025-09-15'
            tracking = f'TRK{order_id:05d}'
        elif order_id <= 200:
            status = 'shipped'
            delivery_date = '2025-10-10'
            tracking = f'TRK{order_id:05d}'
        elif order_id <= 300:
            status = 'processing'
            delivery_date = None
            tracking = None
        elif order_id <= 400:
            status = 'cancelled'
            delivery_date = None
            tracking = None
        elif order_id <= 500:
            status = 'pending_payment'
            delivery_date = None
            tracking = None
        elif order_id <= 600:
            status = 'refunded'
            delivery_date = None
            tracking = f'TRK{order_id:05d}'
        elif order_id <= 700:
            status = 'returned'
            delivery_date = None
            tracking = f'TRK{order_id:05d}'
        elif order_id <= 800:
            status = 'delivered'
            delivery_date = '2025-08-20'
            tracking = f'TRK{order_id:05d}'
        elif order_id <= 900:
            status = 'out_for_delivery'
            delivery_date = '2025-10-08'
            tracking = f'TRK{order_id:05d}'
        else:  # 901-1000
            status = 'delayed'
            delivery_date = '2025-10-15'
            tracking = f'TRK{order_id:05d}'

        # Calculate item details deterministically
        item_count = (order_id % 5) + 1
        total_amount = round(29.99 + (order_id % 100) * 1.5, 2)

        content = {
            'order_id': order_id,
            'status': status,
            'items': item_count,
            'total': f'${total_amount}',
            'tracking_number': tracking,
            'estimated_delivery': delivery_date
        }

        return {
            'success': True,
            'error': None,
            'content': content
        }

    def _hash_arguments(self, arguments: Dict[str, Any]) -> str:
        """Create deterministic hash of arguments"""
        sorted_args = json.dumps(arguments, sort_keys=True)
        return hashlib.md5(f"{sorted_args}_{self.seed}".encode()).hexdigest()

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