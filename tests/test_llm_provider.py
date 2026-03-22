"""Phase 4 tests: LLM providers, base class, factory, ReAct loops (mock-based)."""

from __future__ import annotations

import json
import os
from unittest.mock import MagicMock, patch
from dataclasses import dataclass

import pytest

from google.genai import types

from miniclaw.llm_provider import BaseLLMProvider, LLMError, get_provider


# ── Factory tests ──────────────────────────────────────────────────────


@dataclass
class FakeConfig:
    llm_provider: str
    api_key: str
    model: str


class TestFactory:
    def test_returns_gemini_provider(self):
        from miniclaw.providers.gemini_provider import GeminiProvider
        provider = get_provider(FakeConfig("gemini", "key", "gemini-2.5-flash"))
        assert isinstance(provider, GeminiProvider)

    def test_returns_anthropic_provider(self):
        from miniclaw.providers.anthropic_provider import AnthropicProvider
        provider = get_provider(FakeConfig("claude", "key", "claude-sonnet-4-20250514"))
        assert isinstance(provider, AnthropicProvider)

    def test_unknown_provider_raises(self):
        with pytest.raises(ValueError, match="Unknown provider"):
            get_provider(FakeConfig("gpt", "key", "model"))


# ── Gemini provider tests ─────────────────────────────────────────────


def _text_content(text: str, role: str = "model") -> types.Content:
    return types.Content(role=role, parts=[types.Part.from_text(text=text)])


def _fc_content(calls: list[dict], role: str = "model") -> types.Content:
    parts = [
        types.Part.from_function_call(name=c["name"], args=c.get("args", {}))
        for c in calls
    ]
    return types.Content(role=role, parts=parts)


def _make_gemini_response(content: types.Content, has_function_calls: bool = False):
    resp = MagicMock()
    resp.candidates = [MagicMock(content=content)]
    if has_function_calls:
        fcs = [p.function_call for p in content.parts if p.function_call is not None]
        resp.function_calls = fcs
        resp.text = None
    else:
        resp.function_calls = None
        texts = [p.text for p in content.parts if p.text is not None]
        resp.text = "\n".join(texts) if texts else ""
    return resp


def _user_msg_gemini(text: str) -> types.Content:
    return types.Content(role="user", parts=[types.Part.from_text(text=text)])


class TestGeminiProvider:
    def _make_provider(self):
        from miniclaw.providers.gemini_provider import GeminiProvider
        return GeminiProvider(api_key="fake-key")

    def test_provider_name(self):
        assert self._make_provider().provider_name == "gemini"

    def test_model(self):
        assert self._make_provider().model == "gemini-2.5-flash"

    def test_create_user_message(self):
        msg = self._make_provider().create_user_message("hello")
        assert isinstance(msg, types.Content)
        assert msg.role == "user"
        assert msg.parts[0].text == "hello"

    def test_simple_text_response(self):
        provider = self._make_provider()
        resp = _make_gemini_response(_text_content("The answer is 4."))
        with patch.object(provider._client.models, "generate_content", return_value=resp):
            text, msgs = provider.run_agent_turn(
                "System", [_user_msg_gemini("2+2?")], [], lambda n, i: "{}"
            )
        assert text == "The answer is 4."
        assert len(msgs) == 2

    def test_single_tool_call(self):
        provider = self._make_provider()
        fc = _fc_content([{"name": "list_folder", "args": {"folder_path": "/tmp"}}])
        resp1 = _make_gemini_response(fc, has_function_calls=True)
        resp2 = _make_gemini_response(_text_content("Found 3 files."))
        calls = []
        with patch.object(provider._client.models, "generate_content", side_effect=[resp1, resp2]):
            text, msgs = provider.run_agent_turn(
                "System", [_user_msg_gemini("List /tmp")], [],
                lambda n, i: (calls.append((n, i)), json.dumps({"ok": True}))[1]
            )
        assert text == "Found 3 files."
        assert calls == [("list_folder", {"folder_path": "/tmp"})]
        assert len(msgs) == 4

    def test_max_iterations(self):
        provider = self._make_provider()
        fc = _fc_content([{"name": "loop", "args": {}}])
        resp = _make_gemini_response(fc, has_function_calls=True)
        with patch.object(provider._client.models, "generate_content", return_value=resp):
            with pytest.raises(LLMError, match="maximum iterations"):
                provider.run_agent_turn(
                    "S", [_user_msg_gemini("x")], [], lambda n, i: "{}", max_iterations=3
                )

    def test_messages_not_mutated(self):
        provider = self._make_provider()
        resp = _make_gemini_response(_text_content("Done."))
        original = [_user_msg_gemini("Hi")]
        with patch.object(provider._client.models, "generate_content", return_value=resp):
            provider.run_agent_turn("S", original, [], lambda n, i: "{}")
        assert len(original) == 1

    def test_serialize_roundtrip(self):
        provider = self._make_provider()
        original = [_text_content("Hello", role="user"), _text_content("Hi!", role="model")]
        data = provider.serialize_messages(original)
        restored = provider.deserialize_messages(data)
        assert len(restored) == 2
        assert restored[0].parts[0].text == "Hello"
        assert restored[1].parts[0].text == "Hi!"


# ── Anthropic provider tests ──────────────────────────────────────────


@dataclass
class FakeTextBlock:
    type: str = "text"
    text: str = ""


@dataclass
class FakeToolUseBlock:
    type: str = "tool_use"
    id: str = "toolu_123"
    name: str = ""
    input: dict = None
    def __post_init__(self):
        if self.input is None:
            self.input = {}


@dataclass
class FakeAnthropicResponse:
    content: list = None
    stop_reason: str = "end_turn"
    def __post_init__(self):
        if self.content is None:
            self.content = []


class TestAnthropicProvider:
    def _make_provider(self):
        from miniclaw.providers.anthropic_provider import AnthropicProvider
        return AnthropicProvider(api_key="fake-key")

    def test_provider_name(self):
        assert self._make_provider().provider_name == "claude"

    def test_model(self):
        assert "claude" in self._make_provider().model

    def test_create_user_message(self):
        msg = self._make_provider().create_user_message("hello")
        assert msg == {"role": "user", "content": "hello"}

    def test_simple_text_response(self):
        provider = self._make_provider()
        resp = FakeAnthropicResponse(
            content=[FakeTextBlock(text="The answer is 4.")],
            stop_reason="end_turn",
        )
        with patch.object(provider._client.messages, "create", return_value=resp):
            text, msgs = provider.run_agent_turn(
                "System", [{"role": "user", "content": "2+2?"}], [], lambda n, i: "{}"
            )
        assert text == "The answer is 4."
        assert len(msgs) == 2

    def test_single_tool_call(self):
        provider = self._make_provider()
        resp1 = FakeAnthropicResponse(
            content=[
                FakeTextBlock(text="Let me check."),
                FakeToolUseBlock(id="t1", name="list_folder", input={"folder_path": "/tmp"}),
            ],
            stop_reason="tool_use",
        )
        resp2 = FakeAnthropicResponse(
            content=[FakeTextBlock(text="Found 3 files.")],
            stop_reason="end_turn",
        )
        calls = []
        with patch.object(provider._client.messages, "create", side_effect=[resp1, resp2]):
            text, msgs = provider.run_agent_turn(
                "System", [{"role": "user", "content": "List /tmp"}], [],
                lambda n, i: (calls.append((n, i)), json.dumps({"ok": True}))[1]
            )
        assert text == "Found 3 files."
        assert calls == [("list_folder", {"folder_path": "/tmp"})]
        assert len(msgs) == 4

    def test_max_iterations(self):
        provider = self._make_provider()
        resp = FakeAnthropicResponse(
            content=[FakeToolUseBlock(id="t1", name="loop", input={})],
            stop_reason="tool_use",
        )
        with patch.object(provider._client.messages, "create", return_value=resp):
            with pytest.raises(LLMError, match="maximum iterations"):
                provider.run_agent_turn(
                    "S", [{"role": "user", "content": "x"}], [],
                    lambda n, i: "{}", max_iterations=3
                )

    def test_messages_not_mutated(self):
        provider = self._make_provider()
        resp = FakeAnthropicResponse(
            content=[FakeTextBlock(text="Done.")], stop_reason="end_turn"
        )
        original = [{"role": "user", "content": "Hi"}]
        original_copy = list(original)
        with patch.object(provider._client.messages, "create", return_value=resp):
            provider.run_agent_turn("S", original, [], lambda n, i: "{}")
        assert original == original_copy

    def test_serialize_roundtrip(self):
        provider = self._make_provider()
        original = [
            {"role": "user", "content": "Hello"},
            {"role": "assistant", "content": [{"type": "text", "text": "Hi!"}]},
        ]
        data = provider.serialize_messages(original)
        restored = provider.deserialize_messages(data)
        assert restored[0]["content"] == "Hello"

    def test_auth_error(self):
        provider = self._make_provider()
        import anthropic as anth
        with patch.object(
            provider._client.messages, "create",
            side_effect=anth.AuthenticationError(
                message="invalid key",
                response=MagicMock(status_code=401),
                body={"error": {"message": "invalid key"}},
            ),
        ):
            with pytest.raises(LLMError, match="Authentication failed"):
                provider.run_agent_turn(
                    "S", [{"role": "user", "content": "hi"}], [], lambda n, i: "{}"
                )


# ── Integration tests ─────────────────────────────────────────────────


@pytest.mark.skipif(not os.environ.get("GEMINI_API_KEY"), reason="GEMINI_API_KEY not set")
class TestGeminiIntegration:
    def test_simple_query(self):
        from miniclaw.providers.gemini_provider import GeminiProvider
        provider = GeminiProvider(api_key=os.environ["GEMINI_API_KEY"])
        text, msgs = provider.run_agent_turn(
            "Reply concisely.",
            [_user_msg_gemini("What is 2+2? Reply with just the number.")],
            [], lambda n, i: "{}"
        )
        assert "4" in text


@pytest.mark.skipif(not os.environ.get("ANTHROPIC_API_KEY"), reason="ANTHROPIC_API_KEY not set")
class TestAnthropicIntegration:
    def test_simple_query(self):
        from miniclaw.providers.anthropic_provider import AnthropicProvider
        provider = AnthropicProvider(api_key=os.environ["ANTHROPIC_API_KEY"])
        text, msgs = provider.run_agent_turn(
            "Reply concisely.",
            [{"role": "user", "content": "What is 2+2? Reply with just the number."}],
            [], lambda n, i: "{}"
        )
        assert "4" in text
