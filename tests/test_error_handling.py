"""Phase 9 tests: error handling sweep."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

from google.genai import types

from miniclaw.agent import Agent
from miniclaw.config import Config, SoulConfig
from miniclaw.event_bus import EventBus, ToolEvent
from miniclaw.gateway import Gateway
from miniclaw.tools.excel_tools import read_excel
from miniclaw.tools.folder_tools import list_folder
from miniclaw.tools.search_tools import search_files
from miniclaw.tool_registry import ToolRegistry
from miniclaw.skill_loader import load_skills
from miniclaw.llm_provider import LLMError

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TEST_DATA = str(PROJECT_ROOT / "test_data")


class TestBadFolderPath:
    def test_list_folder_nonexistent(self):
        with pytest.raises(FileNotFoundError):
            list_folder("/nonexistent/path/xyz")

    def test_search_files_nonexistent(self):
        with pytest.raises(FileNotFoundError):
            search_files("/nonexistent/path/xyz", "query")


class TestCorruptXlsx:
    def test_read_excel_corrupt_file(self, tmp_path):
        corrupt = tmp_path / "corrupt.xlsx"
        corrupt.write_text("this is not a real xlsx file")
        with pytest.raises(ValueError, match="not a valid Excel file"):
            read_excel(str(corrupt))

    def test_read_excel_empty_file(self, tmp_path):
        empty = tmp_path / "empty.xlsx"
        empty.write_bytes(b"")
        with pytest.raises(ValueError, match="not a valid Excel file"):
            read_excel(str(empty))

    def test_search_files_skips_corrupt(self, tmp_path):
        corrupt = tmp_path / "bad.xlsx"
        corrupt.write_text("not a real xlsx file")
        result = search_files(str(tmp_path), "anything", file_types="xlsx")
        assert result["files_searched"] == 1
        assert result["total_matches"] == 0


class TestRegistryErrorReturnsJson:
    def test_bad_path_returns_json_error(self):
        bus = EventBus()
        errors: list[ToolEvent] = []
        bus.subscribe("tool_error", lambda e: errors.append(e))
        registry = ToolRegistry(event_bus=bus)
        skills = load_skills(PROJECT_ROOT / "skills")
        impl = {"list_folder": list_folder, "read_excel": read_excel, "search_files": search_files}
        for skill in skills:
            registry.register(skill, impl[skill.name])
        result = json.loads(registry.execute("list_folder", {"folder_path": "/nonexistent/xyz"}))
        assert "FileNotFoundError" in result["error"]
        assert len(errors) == 1

    def test_corrupt_xlsx_returns_json_error(self, tmp_path):
        corrupt = tmp_path / "bad.xlsx"
        corrupt.write_text("not real xlsx")
        registry = ToolRegistry()
        skills = load_skills(PROJECT_ROOT / "skills")
        registry.register(next(s for s in skills if s.name == "read_excel"), read_excel)
        result = json.loads(registry.execute("read_excel", {"file_path": str(corrupt)}))
        assert "not a valid Excel file" in result["error"]


# ── Gateway error handling helpers ─────────────────────────────────────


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
        resp.function_calls = [p.function_call for p in content.parts if p.function_call is not None]
        resp.text = None
    else:
        resp.function_calls = None
        resp.text = "\n".join(p.text for p in content.parts if p.text is not None)
    return resp


def _make_gateway(tmp_path: Path) -> Gateway:
    config = Config(
        llm_provider="gemini", api_key="test-key", model="gemini-2.5-flash",
        soul=SoulConfig(name="MiniClaw", emoji="🦞", content="You are MiniClaw."),
        user_context="", memory="",
        project_root=PROJECT_ROOT,
        workspace_dir=PROJECT_ROOT / "workspace",
        skills_dir=PROJECT_ROOT / "skills",
        session_store_dir=tmp_path / "sessions",
        allowed_folder=str(tmp_path),
    )
    return Gateway(Agent(config), session_id="err-test")


class TestGatewayStaysAlive:
    def test_llm_error_doesnt_crash(self, tmp_path):
        gw = _make_gateway(tmp_path)
        with patch.object(gw.agent._llm._client.models, "generate_content",
                          side_effect=LLMError("Authentication failed")):
            result = gw.process_input("Do something")
        assert "LLM Error" in result.text
        assert "/status" in gw.process_input("/help").text

    def test_unexpected_error_doesnt_crash(self, tmp_path):
        gw = _make_gateway(tmp_path)
        with patch.object(gw.agent, "handle_message", side_effect=RuntimeError("Unexpected")):
            result = gw.process_input("Something")
        assert "RuntimeError" in result.text

    def test_tool_error_during_react_loop(self, tmp_path):
        gw = _make_gateway(tmp_path)
        fc = _fc_content([{"name": "list_folder", "args": {"folder_path": "/nonexistent/xyz"}}])
        resp1 = _make_response(fc, has_function_calls=True)
        resp2 = _make_response(_text_content("That folder doesn't exist."))
        with patch.object(gw.agent._llm._client.models, "generate_content", side_effect=[resp1, resp2]):
            result = gw.process_input("Open /nonexistent/xyz")
        assert len(result.text) > 0


class TestCorruptSession:
    def test_corrupt_session_recovers(self, tmp_path):
        gw = _make_gateway(tmp_path)
        sd = tmp_path / "sessions"; sd.mkdir(exist_ok=True)
        (sd / "err-test.json").write_text("{corrupt!!!")
        assert "Messages: 0" in gw.process_input("/status").text

    def test_readonly_session_dir(self, tmp_path):
        gw = _make_gateway(tmp_path)
        with patch.object(gw.agent, "_save_session", side_effect=OSError("Permission denied")):
            with patch.object(gw.agent._llm._client.models, "generate_content",
                              return_value=_make_response(_text_content("Hello!"))):
                result = gw.process_input("Hello")
        assert len(result.text) > 0


class TestReadmeExists:
    def test_readme_exists(self):
        assert (PROJECT_ROOT / "README.md").is_file()

    def test_readme_has_required_sections(self):
        content = (PROJECT_ROOT / "README.md").read_text()
        for section in ["Architecture Overview", "Prerequisites", "Setup", "Usage",
                        "Architecture Walkthrough", "How to Add a New Skill", "EventBus"]:
            assert section in content
