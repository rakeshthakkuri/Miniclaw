"""Google Gemini provider implementation."""

from __future__ import annotations

import json
import logging
from typing import Any, Callable

from google import genai
from google.genai import types

from miniclaw.llm_provider import BaseLLMProvider, LLMError

logger = logging.getLogger(__name__)


class GeminiProvider(BaseLLMProvider):
    """Wraps the Google Gemini API for multi-turn tool-use conversations."""

    def __init__(self, api_key: str, model: str = "gemini-2.5-flash") -> None:
        self._client = genai.Client(api_key=api_key)
        self._model = model

    @property
    def model(self) -> str:
        return self._model

    @property
    def provider_name(self) -> str:
        return "gemini"

    def run_agent_turn(
        self,
        system_prompt: str,
        messages: list[types.Content],
        tools: list[types.Tool],
        tool_executor: Callable[[str, dict], str],
        max_iterations: int = 10,
    ) -> tuple[str, list[types.Content]]:
        messages = list(messages)

        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            tools=tools,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(
                disable=True,
            ),
            temperature=0.3,
        )

        for iteration in range(max_iterations):
            try:
                response = self._client.models.generate_content(
                    model=self._model,
                    contents=messages,
                    config=config,
                )
            except Exception as e:
                error_name = type(e).__name__
                msg = str(e).lower()
                if "api key" in msg or "authenticate" in msg or "401" in msg or "permission" in msg:
                    raise LLMError("Authentication failed. Check your GEMINI_API_KEY.") from e
                if "429" in msg or "rate" in msg or "quota" in msg or "resource" in msg:
                    raise LLMError("Rate limited by the Gemini API. Please wait and try again.") from e
                raise LLMError(f"Gemini API error ({error_name}): {e}") from e

            function_calls = response.function_calls

            if not function_calls:
                messages.append(response.candidates[0].content)
                return response.text or "", messages

            messages.append(response.candidates[0].content)

            function_response_parts: list[types.Part] = []
            for fc in function_calls:
                logger.debug("Executing tool: %s(%s)", fc.name, fc.args)
                result_json = tool_executor(fc.name, dict(fc.args))
                try:
                    result_dict = json.loads(result_json)
                except json.JSONDecodeError:
                    result_dict = {"result": result_json}
                function_response_parts.append(
                    types.Part.from_function_response(name=fc.name, response=result_dict)
                )

            messages.append(types.Content(role="user", parts=function_response_parts))

        raise LLMError(
            f"Agent exceeded maximum iterations ({max_iterations}). "
            "This may indicate a loop — try a simpler request."
        )

    def create_user_message(self, text: str) -> types.Content:
        return types.Content(role="user", parts=[types.Part.from_text(text=text)])

    def serialize_messages(self, messages: list[types.Content]) -> list[dict]:
        serialized = []
        for msg in messages:
            parts_data = []
            if msg.parts:
                for part in msg.parts:
                    if part.text is not None:
                        parts_data.append({"type": "text", "text": part.text})
                    elif part.function_call is not None:
                        fc = part.function_call
                        parts_data.append({
                            "type": "function_call",
                            "name": fc.name,
                            "args": dict(fc.args) if fc.args else {},
                        })
                    elif part.function_response is not None:
                        fr = part.function_response
                        parts_data.append({
                            "type": "function_response",
                            "name": fr.name,
                            "response": dict(fr.response) if fr.response else {},
                        })
                    elif part.thought is True:
                        parts_data.append({"type": "thought", "text": part.text or ""})
            serialized.append({"role": msg.role, "parts": parts_data})
        return serialized

    def deserialize_messages(self, data: list[dict]) -> list[types.Content]:
        messages = []
        for msg_data in data:
            parts = []
            for p in msg_data.get("parts", []):
                ptype = p.get("type", "text")
                if ptype == "text":
                    parts.append(types.Part.from_text(text=p.get("text", "")))
                elif ptype == "function_call":
                    parts.append(types.Part.from_function_call(
                        name=p["name"], args=p.get("args", {}),
                    ))
                elif ptype == "function_response":
                    parts.append(types.Part.from_function_response(
                        name=p["name"], response=p.get("response", {}),
                    ))
                elif ptype == "thought":
                    parts.append(types.Part.from_text(text=p.get("text", "")))
            messages.append(types.Content(role=msg_data.get("role", "user"), parts=parts))
        return messages
