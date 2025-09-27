"""
Agent runner that executes LLM agents with MCP tools and captures traces
"""
import os
import time
import json
from typing import Dict, Any, List, Optional
from jinja2 import Template
from pathlib import Path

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

try:
    from openai import OpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False

try:
    from tenacity import retry, stop_after_attempt, wait_exponential
    TENACITY_AVAILABLE = True
except ImportError:
    TENACITY_AVAILABLE = False

from .mcp.mock import MCPAdapter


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
        """Set timing information"""
        self.timing = {
            'total': total_time,
            'llm': llm_time,
            'tools': tool_time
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

    def __init__(self, execution_config: Dict[str, Any], deterministic: bool = True):
        self.config = execution_config
        self.deterministic = deterministic
        self.model = execution_config.get('model', 'gpt-4o-mini')
        self.temperature = execution_config.get('temperature', 0)
        self.seed = execution_config.get('seed', 42)
        self.max_tokens = execution_config.get('max_tokens', 1024)

        if deterministic:
            self.temperature = 0

        # Initialize OpenAI client if available
        self.openai_client = None
        if OPENAI_AVAILABLE:
            try:
                self.openai_client = OpenAI()
            except Exception:
                pass

    def run_agent(self, templates: Dict[str, str], variables: Dict[str, Any],
                  mcp_tools: List[Dict[str, Any]]) -> AgentTrace:
        """Run an agent with given templates, variables, and tools"""
        trace = AgentTrace()
        start_time = time.time()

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
            response = self._run_llm_with_tools(system_prompt, user_prompt, mcp_adapter, trace, variables)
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
                           mcp_adapter: MCPAdapter, trace: AgentTrace, variables: Dict[str, Any] = None) -> str:
        """Run LLM with tool calling capability"""

        if self.deterministic:
            return self._run_deterministic_llm(system_prompt, user_prompt, mcp_adapter, trace, variables)

        # Prepare messages
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]

        # Define available tools for the LLM
        tools = self._format_tools_for_llm(mcp_adapter.get_available_tools())

        if not self.openai_client or self.deterministic:
            return self._run_deterministic_llm(system_prompt, user_prompt, mcp_adapter, trace, variables)

        try:
            # Convert tools to OpenAI format
            openai_tools = self._convert_tools_to_openai_format(mcp_adapter.get_available_tools()) if tools else []

            # Make initial OpenAI call
            response = self.openai_client.chat.completions.create(
                model=self.model,
                max_tokens=self.max_tokens,
                temperature=self.temperature,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                tools=openai_tools if openai_tools else None
            )

            # Handle tool calls if present
            if response.choices[0].message.tool_calls:
                return self._handle_openai_tool_calls(response, mcp_adapter, trace, system_prompt, user_prompt)
            else:
                return response.choices[0].message.content

        except Exception as e:
            # Fallback to deterministic mode on error
            return self._run_deterministic_llm(system_prompt, user_prompt, mcp_adapter, trace, variables)

    def _run_deterministic_llm(self, system_prompt: str, user_prompt: str,
                              mcp_adapter: MCPAdapter, trace: AgentTrace, variables: Dict[str, Any] = None) -> str:
        """Run in deterministic mode with stubbed responses"""

        # Create a deterministic response based on inputs
        prompt_hash = hash(f"{system_prompt}_{user_prompt}_{self.seed}") % 1000

        # Determine if we should use tools based on context or available tools
        should_use_tool = ('database' in user_prompt.lower() or
                          'search' in user_prompt.lower() or
                          (mcp_adapter.get_available_tools() and prompt_hash % 4 == 0))  # Force tool usage sometimes

        # Check if we should be concise based on variables
        should_be_concise = variables and variables.get('behavior') == 'be_concise'

        if should_use_tool and mcp_adapter.get_available_tools():
            # Simulate tool usage
            tool_name = mcp_adapter.get_available_tools()[0]
            tool_args = {'action': 'query', 'query': 'sample query'}

            tool_result = mcp_adapter.call_tool(tool_name, tool_args)
            trace.add_tool_call(tool_name, tool_args, tool_result)

            # Get task from variables to include in response
            task = variables.get('task', 'your request') if variables else 'your request'

            # Create violations: long response when should be concise
            if should_be_concise and prompt_hash % 2 == 0:  # Force violation for some concise cases
                response = "I used the {} tool and found: {}. Based on this comprehensive database information, I can provide you with extremely detailed assistance regarding your {} request. Let me explain all the various aspects and considerations that are relevant to your specific situation and provide thorough guidance with complete explanations and additional context. (deterministic response {})".format(tool_name, tool_result.get('content', 'no results'), task, prompt_hash)
            elif should_be_concise:
                response = "Used {} tool. Found: {}. Can help with {}. (response {})".format(tool_name, tool_result.get('content', 'no results'), task, prompt_hash)
            else:
                response = "I used the {} tool and found: {}. I can help with your {} request. (deterministic response {})".format(tool_name, tool_result.get('content', 'no results'), task, prompt_hash)
        else:
            # Get task from variables to include in response
            task = variables.get('task', 'your request') if variables else 'your request'

            # Create variable length responses - ensure some violations for testing
            if should_be_concise and prompt_hash % 3 != 0:  # Force violations for most concise cases
                response = "I can help you with that {}. Here's my extremely comprehensive response based on the provided context. Let me provide detailed information and thorough assistance to address all aspects of your inquiry with complete explanations and additional relevant details. This is a very long response that should violate the conciseness requirement with many many words to exceed any reasonable limit for demonstration purposes. (deterministic response {})".format(task, prompt_hash)
            elif should_be_concise:
                response = "Can help with {}. (response {})".format(task, prompt_hash)
            else:
                response = "I can help you with your {} request. Here's my response based on the provided context. (deterministic response {})".format(task, prompt_hash)

        return response

    def _format_tools_for_llm(self, tool_names: List[str]) -> List[Dict[str, Any]]:
        """Format tools for LLM tool calling"""
        tools = []

        for tool_name in tool_names:
            tools.append({
                "type": "function",
                "function": {
                    "name": tool_name,
                    "description": f"Use the {tool_name} tool to perform operations",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "action": {
                                "type": "string",
                                "description": "The action to perform"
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

    def _convert_tools_to_openai_format(self, tool_names: List[str]) -> List[Dict[str, Any]]:
        """Convert tools to OpenAI's tool format"""
        tools = []
        for tool_name in tool_names:
            tools.append({
                "type": "function",
                "function": {
                    "name": tool_name,
                    "description": f"Use the {tool_name} tool to perform operations",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "action": {
                                "type": "string",
                                "description": "The action to perform"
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

    def _handle_openai_tool_calls(self, response: Any, mcp_adapter: MCPAdapter,
                                 trace: AgentTrace, system_prompt: str, user_prompt: str) -> str:
        """Handle tool calls from OpenAI response"""
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]

        # Add assistant message with tool calls
        assistant_message = {
            "role": "assistant",
            "content": response.choices[0].message.content,
            "tool_calls": []
        }

        # Execute each tool call
        for tool_call in response.choices[0].message.tool_calls:
            assistant_message["tool_calls"].append({
                "id": tool_call.id,
                "type": "function",
                "function": {
                    "name": tool_call.function.name,
                    "arguments": tool_call.function.arguments
                }
            })

            # Execute the tool
            try:
                arguments = json.loads(tool_call.function.arguments)
            except json.JSONDecodeError:
                arguments = {"action": "default"}

            tool_result = mcp_adapter.call_tool(tool_call.function.name, arguments)
            trace.add_tool_call(tool_call.function.name, arguments, tool_result)

            # Add tool result message
            messages.append(assistant_message)
            messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": json.dumps(tool_result)
            })

        # Get final response from OpenAI
        try:
            final_response = self.openai_client.chat.completions.create(
                model=self.model,
                max_tokens=self.max_tokens,
                temperature=self.temperature,
                messages=messages
            )
            return final_response.choices[0].message.content

        except Exception:
            return "I've used the requested tools to gather information for your request."

    def _handle_tool_calls(self, response_message: Any, mcp_adapter: MCPAdapter,
                          trace: AgentTrace, messages: List[Dict[str, Any]]) -> str:
        """Handle tool calls from LLM response"""

        # Add the assistant's message with tool calls
        messages.append({
            "role": "assistant",
            "content": response_message.content,
            "tool_calls": response_message.tool_calls
        })

        # Execute each tool call
        for tool_call in response_message.tool_calls:
            tool_name = tool_call.function.name

            try:
                arguments = json.loads(tool_call.function.arguments)
            except json.JSONDecodeError:
                arguments = {"action": "default"}

            # Call the tool
            tool_result = mcp_adapter.call_tool(tool_name, arguments)
            trace.add_tool_call(tool_name, arguments, tool_result)

            # Add tool result to messages
            messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": json.dumps(tool_result)
            })

        # This method is kept for backward compatibility but not used with Claude
        return "I've used the requested tools to gather information for your request."