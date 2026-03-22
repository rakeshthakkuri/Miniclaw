"""Phase 7 tests: CLI entry point, banner, event display callbacks."""

from __future__ import annotations

import json
from io import StringIO
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest
from rich.console import Console

from miniclaw.main import (
    _on_tool_start,
    _on_tool_end,
    _on_tool_error,
    _summarize_result,
    _print_banner,
    _print_skills,
    main,
)
from miniclaw.event_bus import ToolEvent
from miniclaw.skill_loader import Skill, SkillParameter


class TestSummarizeResult:
    def test_list_folder(self):
        result = json.dumps({"total_count": 5, "excel_count": 3})
        summary = _summarize_result("list_folder", result)
        assert "5 files" in summary
        assert "3 Excel" in summary

    def test_read_excel(self):
        result = json.dumps({"total_rows": 20, "total_columns": 5})
        summary = _summarize_result("read_excel", result)
        assert "20 rows" in summary
        assert "5 columns" in summary

    def test_search_files(self):
        result = json.dumps({"total_matches": 8, "matches": [{"file": "a.xlsx"}]})
        summary = _summarize_result("search_files", result)
        assert "8 matches" in summary
        assert "1 file" in summary

    def test_error_in_result(self):
        result = json.dumps({"error": "File not found"})
        summary = _summarize_result("list_folder", result)
        assert "File not found" in summary

    def test_none_result(self):
        assert _summarize_result("anything", None) == "no result"

    def test_invalid_json(self):
        assert _summarize_result("anything", "not json") == "result received"

    def test_unknown_tool(self):
        result = json.dumps({"some": "data"})
        assert _summarize_result("unknown_tool", result) == "done"


class TestEventCallbacks:
    """Verify event callbacks produce output without crashing."""

    def test_on_tool_start(self, capsys):
        event = ToolEvent(
            event_type="tool_start",
            tool_name="list_folder",
            tool_input={"folder_path": "/tmp"},
        )
        _on_tool_start(event)
        # Just verify no exception — rich writes to its own console

    def test_on_tool_end(self):
        event = ToolEvent(
            event_type="tool_end",
            tool_name="read_excel",
            tool_input={"file_path": "test.xlsx"},
            result=json.dumps({"total_rows": 10, "total_columns": 3}),
            duration_ms=42.5,
        )
        _on_tool_end(event)

    def test_on_tool_error(self):
        event = ToolEvent(
            event_type="tool_error",
            tool_name="list_folder",
            tool_input={"folder_path": "/bad"},
            error="FileNotFoundError: /bad",
            duration_ms=1.0,
        )
        _on_tool_error(event)


class TestBanner:
    def test_banner_prints(self):
        """Banner prints without exception."""
        _print_banner()

    def test_skills_prints(self):
        """Skills summary prints without exception."""
        skills = [
            Skill(
                name="test_skill",
                description="A test",
                parameters=[SkillParameter(name="x", type="string", description="", required=True)],
                instructions="Do stuff",
                path="/fake",
            ),
        ]
        agent = MagicMock()
        agent.skills = skills
        _print_skills(agent)


class TestMainEntryPoint:
    def test_missing_api_key_exits(self, monkeypatch):
        """main() exits cleanly if the API key is missing."""
        monkeypatch.setattr("sys.argv", ["miniclaw"])
        monkeypatch.setenv("LLM_PROVIDER", "gemini")
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        with pytest.raises(SystemExit) as exc_info:
            main()
        assert exc_info.value.code == 1

    def test_quit_command(self, monkeypatch, tmp_path):
        """main() handles /quit and exits the REPL."""
        monkeypatch.setattr("sys.argv", ["miniclaw"])
        monkeypatch.setenv("GEMINI_API_KEY", "test-key")
        # Patch load_config to use tmp session store
        from miniclaw.config import Config, SoulConfig

        PROJECT_ROOT = Path(__file__).resolve().parent.parent
        fake_config = Config(
            llm_provider="gemini",
            api_key="test-key",
            model="gemini-2.5-flash",
            soul=SoulConfig(name="MiniClaw", emoji="🦞", content="You are MiniClaw."),
            user_context="",
            memory="",
            project_root=PROJECT_ROOT,
            workspace_dir=PROJECT_ROOT / "workspace",
            skills_dir=PROJECT_ROOT / "skills",
            session_store_dir=tmp_path / "sessions",
            allowed_folder=str(tmp_path),
        )

        with patch("miniclaw.main.load_config", return_value=fake_config):
            with patch("miniclaw.main.console") as mock_console:
                mock_console.input = MagicMock(return_value="/quit")
                mock_console.print = MagicMock()
                main()

        # Verify /quit was processed (print was called with goodbye)
        print_calls = [str(c) for c in mock_console.print.call_args_list]
        assert any("Goodbye" in c or "👋" in c for c in print_calls)

    def test_eof_exits_gracefully(self, monkeypatch, tmp_path):
        """main() handles EOFError (Ctrl+D) gracefully."""
        monkeypatch.setattr("sys.argv", ["miniclaw"])
        monkeypatch.setenv("GEMINI_API_KEY", "test-key")
        from miniclaw.config import Config, SoulConfig

        PROJECT_ROOT = Path(__file__).resolve().parent.parent
        fake_config = Config(
            llm_provider="gemini",
            api_key="test-key",
            model="gemini-2.5-flash",
            soul=SoulConfig(name="MiniClaw", emoji="🦞", content="You are MiniClaw."),
            user_context="",
            memory="",
            project_root=PROJECT_ROOT,
            workspace_dir=PROJECT_ROOT / "workspace",
            skills_dir=PROJECT_ROOT / "skills",
            session_store_dir=tmp_path / "sessions",
            allowed_folder=str(tmp_path),
        )

        with patch("miniclaw.main.load_config", return_value=fake_config):
            with patch("miniclaw.main.console") as mock_console:
                mock_console.input = MagicMock(side_effect=EOFError)
                mock_console.print = MagicMock()
                main()

        print_calls = [str(c) for c in mock_console.print.call_args_list]
        assert any("Goodbye" in c for c in print_calls)

    def test_help_command(self, monkeypatch, tmp_path):
        """main() processes /help then /quit."""
        monkeypatch.setattr("sys.argv", ["miniclaw"])
        monkeypatch.setenv("GEMINI_API_KEY", "test-key")
        from miniclaw.config import Config, SoulConfig

        PROJECT_ROOT = Path(__file__).resolve().parent.parent
        fake_config = Config(
            llm_provider="gemini",
            api_key="test-key",
            model="gemini-2.5-flash",
            soul=SoulConfig(name="MiniClaw", emoji="🦞", content="You are MiniClaw."),
            user_context="",
            memory="",
            project_root=PROJECT_ROOT,
            workspace_dir=PROJECT_ROOT / "workspace",
            skills_dir=PROJECT_ROOT / "skills",
            session_store_dir=tmp_path / "sessions",
            allowed_folder=str(tmp_path),
        )

        with patch("miniclaw.main.load_config", return_value=fake_config):
            with patch("miniclaw.main.console") as mock_console:
                mock_console.input = MagicMock(side_effect=["/help", "/quit"])
                mock_console.print = MagicMock()
                main()

        print_calls = [str(c) for c in mock_console.print.call_args_list]
        assert any("/status" in c for c in print_calls)
