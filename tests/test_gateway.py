"""Phase 6 tests: Gateway session management, slash commands, message routing."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

from google.genai import types

from miniclaw.agent import Agent
from miniclaw.config import Config, SoulConfig
from miniclaw.gateway import Gateway, CommandResult
from miniclaw.llm_provider import LLMError

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _text_content(text: str, role: str = "model") -> types.Content:
    return types.Content(role=role, parts=[types.Part.from_text(text=text)])


def _make_response(content: types.Content):
    resp = MagicMock()
    resp.candidates = [MagicMock(content=content)]
    resp.function_calls = None
    texts = [p.text for p in content.parts if p.text is not None]
    resp.text = "\n".join(texts) if texts else ""
    return resp


def _make_gateway(tmp_path: Path) -> Gateway:
    config = Config(
        llm_provider="gemini",
        api_key="test-key",
        model="gemini-2.5-flash",
        soul=SoulConfig(name="MiniClaw", emoji="\U0001f99e", content="# Identity\nYou are MiniClaw."),
        user_context="# User\nTimezone: UTC",
        memory="# Memory\nNo facts yet.",
        project_root=PROJECT_ROOT,
        workspace_dir=PROJECT_ROOT / "workspace",
        skills_dir=PROJECT_ROOT / "skills",
        session_store_dir=tmp_path / "sessions",
        allowed_folder=str(tmp_path),
    )
    agent = Agent(config)
    return Gateway(agent, session_id="test-sess")


class TestGatewayInit:
    def test_creates_with_session_id(self, tmp_path):
        gw = _make_gateway(tmp_path)
        assert gw.session_id == "test-sess"

    def test_auto_generates_session_id(self, tmp_path):
        config = Config(
            llm_provider="gemini", api_key="test-key", model="gemini-2.5-flash",
            soul=SoulConfig(name="MiniClaw", emoji="\U0001f99e", content="You are MiniClaw."),
            user_context="", memory="",
            project_root=PROJECT_ROOT,
            workspace_dir=PROJECT_ROOT / "workspace",
            skills_dir=PROJECT_ROOT / "skills",
            session_store_dir=tmp_path / "sessions",
            allowed_folder=str(tmp_path),
        )
        gw = Gateway(Agent(config))
        assert len(gw.session_id) == 8


class TestSlashCommands:
    def test_help(self, tmp_path):
        gw = _make_gateway(tmp_path)
        result = gw.process_input("/help")
        assert result.is_command
        assert "/status" in result.text and "/quit" in result.text

    def test_skills(self, tmp_path):
        result = _make_gateway(tmp_path).process_input("/skills")
        assert "list_folder" in result.text and "read_excel" in result.text

    def test_status(self, tmp_path):
        result = _make_gateway(tmp_path).process_input("/status")
        assert "test-sess" in result.text
        assert "Messages: 0" in result.text
        assert "gemini" in result.text.lower()

    def test_memory(self, tmp_path):
        result = _make_gateway(tmp_path).process_input("/memory")
        assert "Long-Term Memory" in result.text

    def test_clear(self, tmp_path):
        gw = _make_gateway(tmp_path)
        fake_resp = _make_response(_text_content("Hello!"))
        with patch.object(gw.agent._llm._client.models, "generate_content", return_value=fake_resp):
            gw.process_input("Hi there")
        assert "Messages: 2" in gw.process_input("/status").text
        gw.process_input("/clear")
        assert "Messages: 0" in gw.process_input("/status").text

    def test_quit(self, tmp_path):
        result = _make_gateway(tmp_path).process_input("/quit")
        assert result.should_quit and "Goodbye" in result.text

    def test_unknown_command(self, tmp_path):
        result = _make_gateway(tmp_path).process_input("/foobar")
        assert "Unknown command" in result.text

    def test_empty_input(self, tmp_path):
        assert _make_gateway(tmp_path).process_input("").text == ""

    def test_whitespace_input(self, tmp_path):
        assert _make_gateway(tmp_path).process_input("   ").text == ""


class TestMessageRouting:
    def test_routes_to_agent(self, tmp_path):
        gw = _make_gateway(tmp_path)
        with patch.object(gw.agent._llm._client.models, "generate_content",
                          return_value=_make_response(_text_content("Found 5 files."))):
            result = gw.process_input("List the test_data folder")
        assert "5 files" in result.text

    def test_llm_error_handled(self, tmp_path):
        gw = _make_gateway(tmp_path)
        with patch.object(gw.agent._llm._client.models, "generate_content",
                          side_effect=LLMError("Auth failed")):
            result = gw.process_input("Do something")
        assert "LLM Error" in result.text and not result.should_quit

    def test_unexpected_error_handled(self, tmp_path):
        gw = _make_gateway(tmp_path)
        with patch.object(gw.agent, "handle_message", side_effect=RuntimeError("broke")):
            result = gw.process_input("Do something")
        assert "RuntimeError" in result.text


class TestSessionContinuity:
    def test_messages_accumulate(self, tmp_path):
        gw = _make_gateway(tmp_path)
        resp1 = _make_response(_text_content("Here are the files."))
        resp2 = _make_response(_text_content("Here's the summary."))
        with patch.object(gw.agent._llm._client.models, "generate_content", side_effect=[resp1, resp2]):
            gw.process_input("List files")
            gw.process_input("Summarize one")
        assert "Messages: 4" in gw.process_input("/status").text

    def test_new_gateway_loads_existing_session(self, tmp_path):
        gw1 = _make_gateway(tmp_path)
        with patch.object(gw1.agent._llm._client.models, "generate_content",
                          return_value=_make_response(_text_content("Response 1"))):
            gw1.process_input("First message")
        gw2 = Gateway(Agent(gw1.agent._config), session_id="test-sess")
        assert "Messages: 2" in gw2.process_input("/status").text
