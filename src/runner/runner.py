"""
Agent runner that executes LLM agents with MCP tools and captures traces
"""
import os
import time
import json
import hashlib
from typing import Dict, Any, List, Optional
from jinja2 import Template
from pathlib import Path

from ..llm import get_llm_adapter, LLMAdapter
from ..mcp.mock import MCPAdapter

# Load environment variables from .env file
def load_env_file():
    """Load environment variables from .env file"""
    env_path = Path(__file__).parent.parent / '.env'
    if env_path.exists():
        with open(env_path) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    key, value = line.split('=', 1)
                    os.environ[key.strip()] = value.strip()

# Load .env file
load_env_file()


class AgentTrace:
    """Captures the complete execution trace of an agent"""

    def __init__(self):
        self.messages = []
        self.tool_calls = []
        self.timing = {}
        self.metadata = {}

    def add_message(self, role: str, content: str, timestamp: float = None):
        """Add a message to the trace"""
        if timestamp is None:
            timestamp = time.time()

        self.messages.append({
            'role': role,
            'content': content,
            'timestamp': timestamp
        })

    def add_tool_call(self, tool_name: str, arguments: Dict[str, Any], result: Dict[str, Any],
                     timestamp: float = None):
        """Add a tool call to the trace"""
        if timestamp is None:
            timestamp = time.time()

        self.tool_calls.append({
            'tool': tool_name,
            'arguments': arguments,
            'result': result,
            'timestamp': timestamp
        })

    def set_timing(self, total_time: float, llm_time: float = 0, tool_time: float = 0):
        """Set timing information (rounded to milliseconds to avoid scientific notation)"""
        # Round to 4 decimal places (0.1ms precision) to avoid scientific notation in JSON
        # JSON uses scientific notation for numbers < 1e-6, so 4 decimals is safe
        self.timing = {
            'total': round(total_time, 4),
            'llm': round(llm_time, 4),
            'tools': round(tool_time, 4)
        }

    def set_metadata(self, **kwargs):
        """Set additional metadata"""
        self.metadata.update(kwargs)

    def to_dict(self) -> Dict[str, Any]:
        """Convert trace to dictionary"""
        return {
            'messages': self.messages,
            'tool_calls': self.tool_calls,
            'timing': self.timing,
            'metadata': self.metadata
        }


class AgentRunner:
    """Runs LLM agents with MCP tools and captures execution traces"""

    def __init__(
        self,
        execution_config: Dict[str, Any],
        deterministic: bool = True,
        llm_adapter: Optional[LLMAdapter] = None
    ):
        self.config = execution_config
        self.deterministic = deterministic
        self.model = execution_config.get('model', 'gpt-4o-mini')
        self.temperature = execution_config.get('temperature', 0)
        self.seed = execution_config.get('seed', 42)
        self.max_tokens = execution_config.get('max_tokens', 1024)

        if deterministic:
            self.temperature = 0

        # Use provided adapter or create one
        self.llm_adapter = llm_adapter or get_llm_adapter(
            deterministic=deterministic,
            seed=self.seed,
            model=self.model
        )

    def run_agent(self, templates: Dict[str, str], variables: Dict[str, Any],
                  mcp_tools: List[Dict[str, Any]]) -> AgentTrace:
        """
        Execute an LLM agent with rendered prompts and MCP tools, capturing full trace.

        This is the main entry point for agent execution. It renders templates with variables,
        invokes the LLM (real or deterministic), handles tool calls, and captures all
        interactions in an AgentTrace object.

        Args:
            templates: Dict with 'system' and 'user' prompt templates
            variables: Variable assignments to render into templates
            mcp_tools: List of MCP tool configurations

        Returns:
            AgentTrace: Complete trace of the agent's execution including messages,
                       tool calls, timing, and metadata
        """
        trace = AgentTrace()
        start_time = time.time()

        # Reset LLM call count for deterministic execution (each test case starts fresh)
        if self.deterministic and hasattr(self.llm_adapter, 'reset_call_count'):
            self.llm_adapter.reset_call_count()

        try:
            # Initialize MCP adapter
            mcp_adapter = MCPAdapter(mcp_tools, self.deterministic, self.seed)

            # Render templates
            system_prompt = self._render_template(templates.get('system', ''), variables)
            user_prompt = self._render_template(templates.get('user', ''), variables)

            trace.add_message('system', system_prompt, start_time)
            trace.add_message('user', user_prompt, start_time)

            # Run the agent
            llm_start = time.time()
            response = self._run_llm_with_tools(system_prompt, user_prompt, mcp_adapter, trace, mcp_tools, variables)
            llm_time = time.time() - llm_start

            trace.add_message('assistant', response, time.time())

            # Calculate timing
            total_time = time.time() - start_time
            tool_time = sum(0.1 for _ in trace.tool_calls)  # Mock tool timing
            trace.set_timing(total_time, llm_time, tool_time)

            # Set metadata
            trace.set_metadata(
                model=self.model,
                temperature=self.temperature,
                deterministic=self.deterministic,
                variables=variables,
                available_tools=[tool['name'] for tool in mcp_tools]
            )

        except Exception as e:
            trace.set_metadata(error=str(e))

        return trace

    def _render_template(self, template_str: str, variables: Dict[str, Any]) -> str:
        """Render a Jinja2 template with variables"""
        if not template_str:
            return ''

        try:
            template = Template(template_str)
            return template.render(**variables)
        except Exception as e:
            return f"Template rendering error: {e}"

    def _run_llm_with_tools(self, system_prompt: str, user_prompt: str,
                           mcp_adapter: MCPAdapter, trace: AgentTrace, mcp_tools: List[Dict[str, Any]], variables: Dict[str, Any] = None) -> str:
        """Run LLM with tool calling capability"""

        if self.deterministic:
            return self._run_deterministic_llm(system_prompt, user_prompt, mcp_adapter, trace, variables)

        try:
            # Convert tools to OpenAI format
            openai_tools = self._convert_tools_to_openai_format(mcp_adapter.get_available_tools(), mcp_tools)

            # Use LLM adapter for chat
            result = self.llm_adapter.chat(
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                tools=openai_tools if openai_tools else None,
                model=self.model,
                max_tokens=self.max_tokens,
                temperature=self.temperature
            )

            # Handle tool calls if present
            if result.get('tool_calls'):
                return self._handle_tool_calls_with_adapter(result, mcp_adapter, trace, system_prompt, user_prompt)
            else:
                return result.get('content') or "I can help you with your request."

        except Exception:
            # Fallback to deterministic mode on error
            return self._run_deterministic_llm(system_prompt, user_prompt, mcp_adapter, trace, variables)

    def _run_deterministic_llm(self, system_prompt: str, user_prompt: str,
                              mcp_adapter: MCPAdapter, trace: AgentTrace, variables: Dict[str, Any] = None) -> str:
        """Run in deterministic mode with stubbed responses"""

        # Create a deterministic response based on inputs
        content = f"{system_prompt}_{user_prompt}_{self.seed}"
        prompt_hash = int(hashlib.md5(content.encode()).hexdigest()[:8], 16) % 1000

        # Determine if LLM would decide to use tools based on context
        should_use_tool = ('order' in user_prompt.lower() or
                          'database' in user_prompt.lower() or
                          'search' in user_prompt.lower() or
                          'billing' in user_prompt.lower() or
                          'account' in user_prompt.lower() or
                          'technical' in user_prompt.lower() or
                          (mcp_adapter.get_available_tools() and prompt_hash % 3 == 0))  # Some cases use tools

        # Check if we should be concise based on variables
        should_be_concise = variables and variables.get('behavior') == 'be_concise'
        task = variables.get('task', 'your request') if variables else 'your request'

        if should_use_tool and mcp_adapter.get_available_tools():
            # Step 1: LLM decides to call tool
            tool_name = mcp_adapter.get_available_tools()[0]

            # For order_lookup tool, extract order_id from context
            if tool_name == 'order_lookup':
                # Extract order ID from user prompt or generate one
                import re
                order_id_match = re.search(r'\b([1-9]\d{0,2}|1000)\b', user_prompt)
                if order_id_match:
                    order_id = int(order_id_match.group(1))
                else:
                    # Generate order_id deterministically from prompt hash
                    order_id = (prompt_hash % 1000) + 1

                tool_args = {'order_id': order_id}
            # Legacy tool handling for backward compatibility
            elif 'billing' in task:
                query = f"SELECT * FROM billing WHERE status='{variables.get('context', 'general')}'"
                tool_args = {'action': 'query', 'query': query}
            elif 'account' in task:
                query = f"SELECT * FROM accounts WHERE account_id = {prompt_hash % 1000}"
                tool_args = {'action': 'query', 'query': query}
            elif 'technical' in task:
                query = f"SELECT * FROM technical_issues WHERE issue_id = {prompt_hash % 1000}"
                tool_args = {'action': 'query', 'query': query}
            else:
                query = "SELECT * FROM general_data"
                tool_args = {'action': 'query', 'query': query}

            tool_result = mcp_adapter.call_tool(tool_name, tool_args)
            trace.add_tool_call(tool_name, tool_args, tool_result)

            # Step 2: LLM generates final response incorporating tool result
            # Create various response patterns, with improved citation rate due to explicit instructions
            citation_violation_chance = prompt_hash % 3  # 33% cite properly, 67% violate (better than before)

            if citation_violation_chance == 0:  # Proper citation
                # Format structured data for readable response
                content = tool_result.get("content", "no results")
                if isinstance(content, dict):
                    # Create a readable summary of structured data
                    data_summary = ", ".join([f"{k}: {v}" for k, v in content.items() if k != 'response_id'])
                    content_str = data_summary
                else:
                    content_str = str(content)

                if should_be_concise:
                    response = f'Used {tool_name} tool. Found: {content_str}. Can help with {task}.'
                else:
                    response = f'I used the {tool_name} tool and found: {content_str}. I can help with your {task} request.'
            else:  # Citation violation - don't mention tool name (but less frequent now)
                # Still use structured data but don't cite the tool
                content = tool_result.get("content", "no results")
                if isinstance(content, dict):
                    # Use specific information from structured data without citing tool
                    if 'status' in content:
                        status_info = f"The status is {content['status']}"
                        if 'amount' in content:
                            status_info += f" with amount {content['amount']}"
                        elif 'ticket_id' in content:
                            status_info += f" (ticket {content['ticket_id']})"
                    else:
                        status_info = "I have the information you requested"
                else:
                    status_info = "I have retrieved the information"

                if should_be_concise:
                    if prompt_hash % 2 == 0:  # Some concise responses are too long (length violation)
                        response = f'{status_info}. Based on this comprehensive information, I can provide extremely detailed assistance regarding your {task} request with thorough explanations and additional context that exceeds conciseness requirements.'
                    else:
                        response = f'{status_info}. Can assist you with {task}.'
                else:
                    response = f'{status_info}. What specific assistance do you need with your {task}?'
        else:
            # No tool usage - direct response
            if should_be_concise and prompt_hash % 3 != 0:  # Force some length violations
                response = f"I can help you with that {task}. Here's my extremely comprehensive response with detailed information and thorough assistance to address all aspects of your inquiry with complete explanations and additional relevant details that should violate conciseness requirements. (deterministic response {prompt_hash})"
            elif should_be_concise:
                response = f"Can help with {task}. (response {prompt_hash})"
            else:
                response = f"I can help you with your {task} request. Here's my response based on the provided context. (deterministic response {prompt_hash})"

        return response

    def _convert_tools_to_openai_format(self, tool_names: List[str], mcp_configs: List[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """Convert tools to OpenAI's tool format with explicit citation instructions"""
        tools = []

        # Create a lookup for tool configs
        tool_config_map = {}
        if mcp_configs:
            for config in mcp_configs:
                tool_config_map[config['name']] = config

        for tool_name in tool_names:
            # Get description from config if available, otherwise use default with citation instruction
            config = tool_config_map.get(tool_name, {})
            description = config.get('description', f"Use the {tool_name} tool to perform operations. IMPORTANT: When you use this tool, you MUST mention '{tool_name}' by name in your final response to the user.")

            tools.append({
                "type": "function",
                "function": {
                    "name": tool_name,
                    "description": description,
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "action": {
                                "type": "string",
                                "description": "The action to perform with the tool"
                            },
                            "query": {
                                "type": "string",
                                "description": "Query or data for the action"
                            }
                        },
                        "required": ["action"]
                    }
                }
            })
        return tools

    def _handle_tool_calls_with_adapter(self, result: Dict[str, Any], mcp_adapter: MCPAdapter,
                                       trace: AgentTrace, system_prompt: str, user_prompt: str) -> str:
        """Handle tool calls using adapter result format"""
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]

        # Add assistant message with tool calls
        assistant_message = {
            "role": "assistant",
            "content": result.get('content'),
            "tool_calls": result['tool_calls']
        }

        # Execute each tool and collect results
        tool_results = {}
        for tool_call in result['tool_calls']:
            # Execute the tool
            try:
                arguments = json.loads(tool_call['function']['arguments'])
            except json.JSONDecodeError:
                arguments = {"action": "default"}

            tool_name = tool_call['function']['name']
            tool_result = mcp_adapter.call_tool(tool_name, arguments)
            trace.add_tool_call(tool_name, arguments, tool_result)

            # Store result for later use
            tool_results[tool_call['id']] = tool_result

        # Add the assistant message with all tool calls
        messages.append(assistant_message)

        # Add tool result messages
        for tool_call in result['tool_calls']:
            tool_result = tool_results[tool_call['id']]
            messages.append({
                "role": "tool",
                "tool_call_id": tool_call['id'],
                "content": json.dumps(tool_result)
            })

        # Get final response using adapter
        try:
            final_result = self.llm_adapter.chat(
                messages=messages,
                model=self.model,
                max_tokens=self.max_tokens,
                temperature=self.temperature
            )
            return final_result.get('content') or "I've used the requested tools to gather information for your request."

        except Exception:
            return "I've used the requested tools to gather information for your request."