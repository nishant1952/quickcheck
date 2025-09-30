"""
LLM Adapter Package

Provides unified interface for all LLM interactions in QuickCheck.
"""
from .adapter import LLMAdapter, get_llm_adapter

__all__ = ['LLMAdapter', 'get_llm_adapter']