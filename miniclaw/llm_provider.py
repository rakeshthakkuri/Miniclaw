"""Base LLM provider interface and factory.

Defines the abstract contract that all LLM providers must implement, and a
factory function that returns the correct provider based on config. agent.py
only imports from this module — it never touches an SDK directly.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Callable


class LLMError(Exception):
    """Human-readable error from an LLM provider."""


class BaseLLMProvider(ABC):
    """Abstract interface for LLM providers.

    Any provider must implement these methods. This is the contract that makes
    agent.py model-agnostic.
    """

    @property
    @abstractmethod
    def model(self) -> str:
        """The model identifier in use."""
        ...

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Short name for display (e.g. 'gemini', 'claude')."""
        ...

    @abstractmethod
    def run_agent_turn(
        self,
        system_prompt: str,
        messages: list,
        tools: list,
        tool_executor: Callable[[str, dict], str],
        max_iterations: int = 10,
    ) -> tuple[str, list]:
        """Execute a full ReAct loop and return (text, updated_messages)."""
        ...

    @abstractmethod
    def create_user_message(self, text: str) -> Any:
        """Create a user message in this provider's format."""
        ...

    @abstractmethod
    def serialize_messages(self, messages: list) -> list[dict]:
        """Convert provider message objects to JSON-safe dicts."""
        ...

    @abstractmethod
    def deserialize_messages(self, data: list[dict]) -> list:
        """Convert JSON dicts back to provider message objects."""
        ...


def get_provider(config: Any) -> BaseLLMProvider:
    """Factory — returns the correct provider based on config.llm_provider.

    Uses lazy imports so the unused SDK is never loaded.
    """
    if config.llm_provider == "claude":
        from miniclaw.providers.anthropic_provider import AnthropicProvider
        return AnthropicProvider(api_key=config.api_key, model=config.model)

    if config.llm_provider == "gemini":
        from miniclaw.providers.gemini_provider import GeminiProvider
        return GeminiProvider(api_key=config.api_key, model=config.model)

    raise ValueError(f"Unknown provider: {config.llm_provider}")
