"""Anthropic Claude provider implementation."""

from __future__ import annotations

import json
import logging
from typing import Any, Callable

import anthropic

from miniclaw.llm_provider import BaseLLMProvider, LLMError

logger = logging.getLogger(__name__)


class AnthropicProvider(BaseLLMProvider):
    """Wraps the Anthropic API for multi-turn tool-use conversations."""

    def __init__(self, api_key: str, model: str = "claude-sonnet-4-20250514") -> None:
        self._client = anthropic.Anthropic(api_key=api_key)
        self._model = model

    @property
    def model(self) -> str:
        return self._model

    @property
    def provider_name(self) -> str:
        return "claude"

    def run_agent_turn(
        self,
        system_prompt: str,
        messages: list[dict],
        tools: list[dict],
        tool_executor: Callable[[str, dict], str],
        max_iterations: int = 10,
    ) -> tuple[str, list[dict]]:
        messages = list(messages)

        for iteration in range(max_iterations):
            try:
                response = self._client.messages.create(
                    model=self._model,
                    max_tokens=4096,
                    system=system_prompt,
                    messages=messages,
                    tools=tools,
                )
            except anthropic.AuthenticationError as e:
                raise LLMError("Authentication failed. Check your ANTHROPIC_API_KEY.") from e
            except anthropic.RateLimitError as e:
                raise LLMError("Rate limited by the Anthropic API. Please wait and try again.") from e
            except anthropic.APIConnectionError as e:
                raise LLMError(f"Could not connect to the Anthropic API: {e}") from e
            except anthropic.APIError as e:
                raise LLMError(f"Anthropic API error: {e}") from e

            assistant_content = response.content
            messages.append({
                "role": "assistant",
                "content": _serialize_content_blocks(assistant_content),
            })

            if response.stop_reason == "end_turn":
                return _extract_text(assistant_content), messages

            tool_use_blocks = [b for b in assistant_content if b.type == "tool_use"]
            if not tool_use_blocks:
                return _extract_text(assistant_content), messages

            tool_results: list[dict] = []
            for block in tool_use_blocks:
                logger.debug("Executing tool: %s(%s)", block.name, block.input)
                result_json = tool_executor(block.name, dict(block.input))
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": result_json,
                })

            messages.append({"role": "user", "content": tool_results})

        raise LLMError(
            f"Agent exceeded maximum iterations ({max_iterations}). "
            "This may indicate a loop — try a simpler request."
        )

    def create_user_message(self, text: str) -> dict:
        return {"role": "user", "content": text}

    def serialize_messages(self, messages: list[dict]) -> list[dict]:
        serialized = []
        for msg in messages:
            content = msg.get("content")
            if isinstance(content, str):
                serialized.append(msg)
            elif isinstance(content, list):
                parts = []
                for block in content:
                    if hasattr(block, "type"):
                        if block.type == "text":
                            parts.append({"type": "text", "text": block.text})
                        elif block.type == "tool_use":
                            parts.append({
                                "type": "tool_use",
                                "id": block.id,
                                "name": block.name,
                                "input": dict(block.input),
                            })
                    else:
                        parts.append(block)
                serialized.append({"role": msg["role"], "content": parts})
            else:
                serialized.append(msg)
        return serialized

    def deserialize_messages(self, data: list[dict]) -> list[dict]:
        return data


def _serialize_content_blocks(content: list[Any]) -> list[dict]:
    result = []
    for block in content:
        if block.type == "text":
            result.append({"type": "text", "text": block.text})
        elif block.type == "tool_use":
            result.append({
                "type": "tool_use",
                "id": block.id,
                "name": block.name,
                "input": block.input,
            })
    return result


def _extract_text(content: list[Any]) -> str:
    parts = [b.text for b in content if b.type == "text"]
    return "\n".join(parts)
