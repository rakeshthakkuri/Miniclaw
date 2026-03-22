"""Phase 5 tests: Agent initialization, context assembly, session persistence.

Tests default to gemini provider with mocked Gemini client.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

from google.genai import types

from miniclaw.agent import Agent, SYSTEM_PROMPT_TEMPLATE
from miniclaw.config import Config, SoulConfig
from miniclaw.event_bus import EventBus

PROJECT_ROOT = Path(__file__).resolve().parent.parent


# ── Helpers ────────────────────────────────────────────────────────────


def _text_content(text: str, role: str = "model") -> types.Content:
    return types.Content(role=role, parts=[types.Part.from_text(text=text)])


def _fc_content(calls: list[dict], role: str = "model") -> types.Content:
    parts = [
        types.Part.from_function_call(name=c["name"], args=c.get("args", {}))
        for c in calls
    ]
    return types.Content(role=role, parts=parts)


def _make_response(content: types.Content, has_function_calls: bool = False):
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


def _make_config(tmp_path: Path, api_key: str = "test-key", provider: str = "gemini") -> Config:
    return Config(
        llm_provider=provider,
        api_key=api_key,
        model="gemini-2.5-flash" if provider == "gemini" else "claude-sonnet-4-20250514",
        soul=SoulConfig(name="MiniClaw", emoji="\U0001f99e", content="# Identity\nYou are MiniClaw."),
        user_context="# User\nTimezone: UTC",
        memory="# Memory\nNo facts yet.",
        project_root=PROJECT_ROOT,
        workspace_dir=PROJECT_ROOT / "workspace",
        skills_dir=PROJECT_ROOT / "skills",
        session_store_dir=tmp_path / "sessions",
        allowed_folder=str(tmp_path),
    )


class TestAgentInit:
    def test_loads_three_skills(self, tmp_path):
        agent = Agent(_make_config(tmp_path))
        assert len(agent.skills) == 3

    def test_registry_has_three_tools_gemini(self, tmp_path):
        agent = Agent(_make_config(tmp_path, provider="gemini"))
        tools = agent.registry.to_gemini_tools()
        assert len(tools[0].function_declarations) == 3

    def test_registry_has_three_tools_anthropic(self, tmp_path):
        agent = Agent(_make_config(tmp_path, provider="claude"))
        tools = agent.registry.to_anthropic_tools()
        assert len(tools) == 3

    def test_session_store_created(self, tmp_path):
        Agent(_make_config(tmp_path))
        assert (tmp_path / "sessions").is_dir()

    def test_custom_event_bus(self, tmp_path):
        bus = EventBus()
        agent = Agent(_make_config(tmp_path), event_bus=bus)
        assert agent.registry.event_bus is bus

    def test_provider_name_gemini(self, tmp_path):
        agent = Agent(_make_config(tmp_path, provider="gemini"))
        assert agent.llm.provider_name == "gemini"

    def test_provider_name_claude(self, tmp_path):
        agent = Agent(_make_config(tmp_path, provider="claude"))
        assert agent.llm.provider_name == "claude"


class TestSystemPrompt:
    def test_contains_soul(self, tmp_path):
        agent = Agent(_make_config(tmp_path))
        prompt = agent._assemble_system_prompt()
        assert "MiniClaw" in prompt
        assert "# Identity" in prompt

    def test_contains_user_context(self, tmp_path):
        prompt = Agent(_make_config(tmp_path))._assemble_system_prompt()
        assert "User" in prompt

    def test_contains_skills(self, tmp_path):
        prompt = Agent(_make_config(tmp_path))._assemble_system_prompt()
        assert "<available_skills>" in prompt
        assert "list_folder" in prompt

    def test_contains_memory(self, tmp_path):
        prompt = Agent(_make_config(tmp_path))._assemble_system_prompt()
        assert "Memory" in prompt

    def test_contains_current_time(self, tmp_path):
        prompt = Agent(_make_config(tmp_path))._assemble_system_prompt()
        assert "T" in prompt.split("# Current Time")[1][:30]

    def test_contains_instructions(self, tmp_path):
        prompt = Agent(_make_config(tmp_path))._assemble_system_prompt()
        assert "Use your tools" in prompt


class TestSessionPersistence:
    def test_new_session_created(self, tmp_path):
        agent = Agent(_make_config(tmp_path))
        session = agent._load_session("test123")
        assert session["session_id"] == "test123"
        assert session["messages"] == []

    def test_session_saved_and_loaded(self, tmp_path):
        agent = Agent(_make_config(tmp_path))
        session = {
            "session_id": "abc",
            "created_at": "2026-01-01T00:00:00",
            "messages": [
                {"role": "user", "parts": [{"type": "text", "text": "Hello"}]},
                {"role": "model", "parts": [{"type": "text", "text": "Hi!"}]},
            ],
        }
        agent._save_session("abc", session)
        loaded = agent._load_session("abc")
        assert loaded["session_id"] == "abc"
        assert len(loaded["messages"]) == 2

    def test_corrupt_session_starts_fresh(self, tmp_path):
        agent = Agent(_make_config(tmp_path))
        session_dir = tmp_path / "sessions"
        session_dir.mkdir(exist_ok=True)
        (session_dir / "bad.json").write_text("{corrupt", encoding="utf-8")
        session = agent._load_session("bad")
        assert session["messages"] == []

    def test_session_id_generation(self):
        sid = Agent.new_session_id()
        assert len(sid) == 8
        assert sid.isalnum()


class TestSerializeRoundtripGemini:
    def test_roundtrip_text(self, tmp_path):
        agent = Agent(_make_config(tmp_path, provider="gemini"))
        original = [_text_content("Hello", role="user")]
        serialized = agent.llm.serialize_messages(original)
        restored = agent.llm.deserialize_messages(serialized)
        assert len(restored) == 1
        assert restored[0].role == "user"
        assert restored[0].parts[0].text == "Hello"

    def test_roundtrip_function_call(self, tmp_path):
        agent = Agent(_make_config(tmp_path, provider="gemini"))
        original = [_fc_content([{"name": "test", "args": {"x": 1}}])]
        serialized = agent.llm.serialize_messages(original)
        restored = agent.llm.deserialize_messages(serialized)
        assert restored[0].parts[0].function_call.name == "test"

    def test_roundtrip_function_response(self, tmp_path):
        agent = Agent(_make_config(tmp_path, provider="gemini"))
        part = types.Part.from_function_response(name="test", response={"result": 42})
        original = [types.Content(role="user", parts=[part])]
        serialized = agent.llm.serialize_messages(original)
        restored = agent.llm.deserialize_messages(serialized)
        assert restored[0].parts[0].function_response.name == "test"


class TestSerializeRoundtripAnthropic:
    def test_roundtrip_text(self, tmp_path):
        agent = Agent(_make_config(tmp_path, provider="claude"))
        original = [{"role": "user", "content": "Hello"}]
        serialized = agent.llm.serialize_messages(original)
        restored = agent.llm.deserialize_messages(serialized)
        assert restored == original

    def test_roundtrip_tool_result(self, tmp_path):
        agent = Agent(_make_config(tmp_path, provider="claude"))
        original = [{"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": "t1", "content": "{}"}
        ]}]
        serialized = agent.llm.serialize_messages(original)
        restored = agent.llm.deserialize_messages(serialized)
        assert restored == original


class TestHandleMessageGemini:
    def test_delegates_to_llm_and_saves(self, tmp_path):
        agent = Agent(_make_config(tmp_path))
        content = _text_content("I found 5 files.")
        fake_response = _make_response(content)

        with patch.object(agent._llm._client.models, "generate_content", return_value=fake_response):
            result = agent.handle_message("List the test_data folder", "sess1")

        assert "5 files" in result
        session_path = tmp_path / "sessions" / "sess1.json"
        assert session_path.is_file()
        saved = json.loads(session_path.read_text())
        assert len(saved["messages"]) == 2

    def test_follow_up_message_loads_history(self, tmp_path):
        agent = Agent(_make_config(tmp_path))
        resp1 = _make_response(_text_content("Here are the files."))
        resp2 = _make_response(_text_content("Sure, here's the summary."))

        with patch.object(agent._llm._client.models, "generate_content", side_effect=[resp1, resp2]):
            agent.handle_message("List files", "sess2")
            agent.handle_message("Summarize the first one", "sess2")

        saved = json.loads((tmp_path / "sessions" / "sess2.json").read_text())
        assert len(saved["messages"]) == 4
        assert saved["messages"][0]["parts"][0]["text"] == "List files"

    def test_tool_call_flow(self, tmp_path):
        agent = Agent(_make_config(tmp_path))
        test_data_path = str(PROJECT_ROOT / "test_data")

        fc_content = _fc_content([{"name": "list_folder", "args": {"folder_path": test_data_path}}])
        resp1 = _make_response(fc_content, has_function_calls=True)
        resp2 = _make_response(_text_content("Found 5 Excel files in test_data."))

        with patch.object(agent._llm._client.models, "generate_content", side_effect=[resp1, resp2]):
            result = agent.handle_message("Open test_data", "sess3")

        assert "5" in result
        saved = json.loads((tmp_path / "sessions" / "sess3.json").read_text())
        assert len(saved["messages"]) == 4
