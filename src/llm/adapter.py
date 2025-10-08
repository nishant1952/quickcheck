"""
Unified LLM Adapter

Single abstraction layer for all LLM interactions. Supports:
- Variable generation (bounded prompts)
- Agent chat (with tool support)
- Property judging (evaluation)

Benefits:
- Single point to swap providers (OpenAI → Anthropic, Azure, etc.)
- Consistent error handling, retries, logging
- Easy testing with stub implementations
"""
from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional, Union
import hashlib
import time


class LLMAdapter(ABC):
    """Abstract base class for LLM adapters"""

    @abstractmethod
    def generate(
        self,
        prompt: str,
        system_message: Optional[str] = None,
        max_tokens: int = 50,
        temperature: float = 0.7
    ) -> str:
        """
        Generate short text from a prompt (for variable generation)

        Args:
            prompt: The user prompt
            system_message: Optional system message
            max_tokens: Maximum tokens to generate
            temperature: Sampling temperature (0 = deterministic, 1 = creative)

        Returns:
            Generated text string
        """
        pass

    @abstractmethod
    def chat(
        self,
        messages: List[Dict[str, str]],
        tools: Optional[List[Dict[str, Any]]] = None,
        model: Optional[str] = None,
        max_tokens: int = 1024,
        temperature: float = 0
    ) -> Dict[str, Any]:
        """
        Chat completion with optional tool calling (for agent execution)

        Args:
            messages: List of message dicts with 'role' and 'content'
            tools: Optional list of tools in OpenAI format
            model: Optional model override
            max_tokens: Maximum tokens to generate
            temperature: Sampling temperature

        Returns:
            Dict with 'content', 'tool_calls', etc.
        """
        pass

    @abstractmethod
    def judge(
        self,
        requirement: str,
        context: Dict[str, Any],
        response: str,
        max_tokens: int = 200,
        temperature: float = 0
    ) -> Dict[str, Any]:
        """
        Evaluate if a response satisfies a requirement (for property judging)

        Args:
            requirement: The requirement description
            context: Context variables
            response: The response to evaluate
            max_tokens: Maximum tokens to generate
            temperature: Sampling temperature

        Returns:
            Dict with 'passes': bool, 'explanation': str
        """
        pass


class OpenAIAdapter(LLMAdapter):
    """OpenAI API adapter"""

    def __init__(
        self,
        default_model: str = "gpt-4o-mini",
        api_key: Optional[str] = None
    ):
        """
        Initialize OpenAI adapter

        Args:
            default_model: Default model to use
            api_key: Optional API key (uses env var if not provided)
        """
        try:
            from openai import OpenAI
            self.client = OpenAI(api_key=api_key) if api_key else OpenAI()
            self.default_model = default_model
            self._available = True
        except ImportError:
            self._available = False
            raise ImportError(
                "OpenAI package not available. Install with: pip install openai"
            )

    def generate(
        self,
        prompt: str,
        system_message: Optional[str] = None,
        max_tokens: int = 50,
        temperature: float = 0.7
    ) -> str:
        """Generate short text using OpenAI"""
        if not self._available:
            raise RuntimeError("OpenAI client not initialized")

        default_system = (
            "Generate a short, realistic example (5-10 words max). "
            "Output ONLY the generated text, no quotes or explanation."
        )

        response = self.client.chat.completions.create(
            model=self.default_model,
            max_tokens=max_tokens,
            temperature=temperature,
            messages=[
                {"role": "system", "content": system_message or default_system},
                {"role": "user", "content": prompt}
            ]
        )

        result = response.choices[0].message.content.strip()

        # Enforce word limit for bounded generation
        words = result.split()
        if len(words) > 15:
            result = ' '.join(words[:15])

        return result

    def chat(
        self,
        messages: List[Dict[str, str]],
        tools: Optional[List[Dict[str, Any]]] = None,
        model: Optional[str] = None,
        max_tokens: int = 1024,
        temperature: float = 0
    ) -> Dict[str, Any]:
        """Chat completion with OpenAI"""
        if not self._available:
            raise RuntimeError("OpenAI client not initialized")

        kwargs = {
            "model": model or self.default_model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": messages
        }

        if tools:
            kwargs["tools"] = tools

        response = self.client.chat.completions.create(**kwargs)

        message = response.choices[0].message

        result = {
            "content": message.content,
            "role": "assistant",
            "tool_calls": []
        }

        if hasattr(message, 'tool_calls') and message.tool_calls:
            result["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments
                    }
                }
                for tc in message.tool_calls
            ]

        return result

    def judge(
        self,
        requirement: str,
        context: Dict[str, Any],
        response: str,
        max_tokens: int = 200,
        temperature: float = 0
    ) -> Dict[str, Any]:
        """Evaluate requirement using OpenAI"""
        if not self._available:
            raise RuntimeError("OpenAI client not initialized")

        import json

        judge_prompt = (
            f"Evaluate if the following response satisfies this requirement: {requirement}\n\n"
            f"Context variables: {json.dumps(context)}\n"
            f"Response: {response}\n\n"
            f"Be fair and reasonable in your evaluation:\n"
            f"- A response is HELPFUL if it addresses the user's question, provides useful information, "
            f"and guides them appropriately (even if it refers them to another resource).\n"
            f"- A response is NOT helpful only if it ignores the question, provides wrong information, "
            f"or is dismissive/unhelpful in tone.\n"
            f"- If the response acknowledges the issue, provides status information, and suggests reasonable "
            f"next steps, it should be considered helpful.\n\n"
            f"Answer with YES or NO, followed by a brief explanation."
        )

        judge_response = self.client.chat.completions.create(
            model=self.default_model,
            max_tokens=max_tokens,
            temperature=temperature,
            messages=[
                {
                    "role": "system",
                    "content": "You are a fair and reasonable property judge. Evaluate whether responses "
                               "genuinely satisfy requirements, using common sense. Be neither too lenient nor too strict."
                },
                {"role": "user", "content": judge_prompt}
            ]
        )

        judgment = judge_response.choices[0].message.content.strip()

        return {
            "passes": judgment.upper().startswith('YES'),
            "explanation": judgment
        }


class StubLLMAdapter(LLMAdapter):
    """Deterministic stub adapter for testing"""

    def __init__(self, seed: int = 42):
        """
        Initialize stub adapter

        Args:
            seed: Random seed for deterministic generation
        """
        self.seed = seed
        self.call_count = 0

    def reset_call_count(self):
        """Reset call count to 0 for deterministic test case execution"""
        self.call_count = 0

    def generate(
        self,
        prompt: str,
        system_message: Optional[str] = None,
        max_tokens: int = 50,
        temperature: float = 0.7
    ) -> str:
        """Generate deterministic stub responses"""
        content = f"{prompt}_{self.seed}_{self.call_count}"
        hash_val = int(hashlib.md5(content.encode()).hexdigest()[:8], 16)

        self.call_count += 1

        # Generate simple, predictable variations
        variations = [
            "test",
            "minimal",
            "simple",
            "basic test case",
            "example scenario",
            "minimal test case scenario"
        ]

        return variations[hash_val % len(variations)]

    def chat(
        self,
        messages: List[Dict[str, str]],
        tools: Optional[List[Dict[str, Any]]] = None,
        model: Optional[str] = None,
        max_tokens: int = 1024,
        temperature: float = 0
    ) -> Dict[str, Any]:
        """Deterministic stub chat responses"""
        # This should not be called in deterministic mode
        # The runner has its own deterministic logic
        return {
            "content": "Stub response from deterministic mode",
            "role": "assistant",
            "tool_calls": []
        }

    def judge(
        self,
        requirement: str,
        context: Dict[str, Any],
        response: str,
        max_tokens: int = 200,
        temperature: float = 0
    ) -> Dict[str, Any]:
        """Deterministic stub judging (should use rule-based instead)"""
        # In deterministic mode, judge.py uses rule-based checking
        # This is just a fallback
        return {
            "passes": True,
            "explanation": "Stub judgment (deterministic mode uses rule-based checking)"
        }


def get_llm_adapter(
    deterministic: bool = False,
    seed: int = 42,
    model: str = "gpt-4o-mini",
    api_key: Optional[str] = None
) -> LLMAdapter:
    """
    Factory function to get appropriate LLM adapter

    Args:
        deterministic: If True, use stub adapter. If False, use OpenAI.
        seed: Random seed for stub adapter
        model: Model name for OpenAI adapter
        api_key: Optional API key for OpenAI

    Returns:
        LLMAdapter instance
    """
    if deterministic:
        return StubLLMAdapter(seed=seed)
    else:
        try:
            return OpenAIAdapter(default_model=model, api_key=api_key)
        except ImportError:
            # Fallback to stub if OpenAI not available
            return StubLLMAdapter(seed=seed)