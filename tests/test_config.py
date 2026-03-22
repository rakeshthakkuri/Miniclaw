"""Phase 1 tests: workspace files and config loader (dual-provider)."""

import os
from pathlib import Path

import pytest

from miniclaw.config import Config, SoulConfig, load_config, _parse_frontmatter

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class TestParseFrontmatter:
    def test_valid_frontmatter(self):
        text = "---\nname: Test\nemoji: X\n---\n\n# Body here"
        meta, body = _parse_frontmatter(text)
        assert meta == {"name": "Test", "emoji": "X"}
        assert body == "# Body here"

    def test_no_frontmatter(self):
        text = "# Just a markdown file\nWith content."
        meta, body = _parse_frontmatter(text)
        assert meta == {}
        assert body == text

    def test_empty_frontmatter(self):
        text = "---\n---\n\nBody"
        meta, body = _parse_frontmatter(text)
        assert meta == {}
        assert body == "Body"


class TestWorkspaceFiles:
    def test_soul_md_exists(self):
        assert (PROJECT_ROOT / "workspace" / "SOUL.md").is_file()

    def test_user_md_exists(self):
        assert (PROJECT_ROOT / "workspace" / "USER.md").is_file()

    def test_memory_md_exists(self):
        assert (PROJECT_ROOT / "workspace" / "MEMORY.md").is_file()


class TestConfigGemini:
    def test_load_gemini_config(self, monkeypatch):
        monkeypatch.setenv("LLM_PROVIDER", "gemini")
        monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        cfg = load_config(PROJECT_ROOT)
        assert cfg.llm_provider == "gemini"
        assert cfg.api_key == "test-gemini-key"
        assert "gemini" in cfg.model

    def test_default_provider_is_gemini(self, monkeypatch):
        monkeypatch.delenv("LLM_PROVIDER", raising=False)
        monkeypatch.setenv("GEMINI_API_KEY", "test-key")
        cfg = load_config(PROJECT_ROOT)
        assert cfg.llm_provider == "gemini"

    def test_missing_gemini_key_raises(self, monkeypatch):
        monkeypatch.setenv("LLM_PROVIDER", "gemini")
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)
        with pytest.raises(ValueError, match="GEMINI_API_KEY"):
            load_config(PROJECT_ROOT)


class TestConfigClaude:
    def test_load_claude_config(self, monkeypatch):
        monkeypatch.setenv("LLM_PROVIDER", "claude")
        monkeypatch.setenv("ANTHROPIC_API_KEY", "test-claude-key")
        cfg = load_config(PROJECT_ROOT)
        assert cfg.llm_provider == "claude"
        assert cfg.api_key == "test-claude-key"
        assert "claude" in cfg.model

    def test_missing_claude_key_raises(self, monkeypatch):
        monkeypatch.setenv("LLM_PROVIDER", "claude")
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
            load_config(PROJECT_ROOT)


class TestConfigGeneral:
    def test_unknown_provider_raises(self, monkeypatch):
        monkeypatch.setenv("LLM_PROVIDER", "gpt")
        with pytest.raises(ValueError, match="Unknown LLM_PROVIDER"):
            load_config(PROJECT_ROOT)

    def test_model_override(self, monkeypatch):
        monkeypatch.setenv("LLM_PROVIDER", "gemini")
        monkeypatch.setenv("GEMINI_API_KEY", "key")
        monkeypatch.setenv("LLM_MODEL", "gemini-2.5-pro")
        cfg = load_config(PROJECT_ROOT)
        assert cfg.model == "gemini-2.5-pro"

    def test_soul_frontmatter_parsed(self, monkeypatch):
        monkeypatch.setenv("LLM_PROVIDER", "gemini")
        monkeypatch.setenv("GEMINI_API_KEY", "key")
        cfg = load_config(PROJECT_ROOT)
        assert cfg.soul.name == "MiniClaw"
        assert cfg.soul.emoji == "🦞"

    def test_user_context_loaded(self, monkeypatch):
        monkeypatch.setenv("LLM_PROVIDER", "gemini")
        monkeypatch.setenv("GEMINI_API_KEY", "key")
        cfg = load_config(PROJECT_ROOT)
        assert "Asia/Kolkata" in cfg.user_context

    def test_directories_set(self, monkeypatch):
        monkeypatch.setenv("LLM_PROVIDER", "gemini")
        monkeypatch.setenv("GEMINI_API_KEY", "key")
        cfg = load_config(PROJECT_ROOT)
        assert cfg.workspace_dir == PROJECT_ROOT / "workspace"
        assert cfg.skills_dir == PROJECT_ROOT / "skills"


class TestConfigAllowedFolder:
    def test_allowed_folder_from_env(self, monkeypatch, tmp_path):
        folder = tmp_path / "sandbox"
        folder.mkdir()
        monkeypatch.setenv("LLM_PROVIDER", "gemini")
        monkeypatch.setenv("GEMINI_API_KEY", "key")
        monkeypatch.setenv("ALLOWED_FOLDER", str(folder))
        cfg = load_config(PROJECT_ROOT)
        assert cfg.allowed_folder == str(folder.resolve())

    def test_allowed_folder_defaults_to_cwd(self, monkeypatch):
        monkeypatch.setenv("LLM_PROVIDER", "gemini")
        monkeypatch.setenv("GEMINI_API_KEY", "key")
        monkeypatch.delenv("ALLOWED_FOLDER", raising=False)
        cfg = load_config(PROJECT_ROOT)
        assert cfg.allowed_folder  # should be set to cwd

    def test_nonexistent_folder_raises(self, monkeypatch):
        monkeypatch.setenv("LLM_PROVIDER", "gemini")
        monkeypatch.setenv("GEMINI_API_KEY", "key")
        monkeypatch.setenv("ALLOWED_FOLDER", "/nonexistent/folder/xyz")
        with pytest.raises(ValueError, match="ALLOWED_FOLDER"):
            load_config(PROJECT_ROOT)


class TestConfigTelegram:
    def test_telegram_token_loaded(self, monkeypatch):
        monkeypatch.setenv("LLM_PROVIDER", "gemini")
        monkeypatch.setenv("GEMINI_API_KEY", "key")
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "fake-token")
        cfg = load_config(PROJECT_ROOT)
        assert cfg.telegram_bot_token == "fake-token"

    def test_telegram_token_none_when_missing(self, monkeypatch):
        monkeypatch.setenv("LLM_PROVIDER", "gemini")
        monkeypatch.setenv("GEMINI_API_KEY", "key")
        monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
        cfg = load_config(PROJECT_ROOT)
        assert cfg.telegram_bot_token is None

    def test_telegram_allowed_users_parsed(self, monkeypatch):
        monkeypatch.setenv("LLM_PROVIDER", "gemini")
        monkeypatch.setenv("GEMINI_API_KEY", "key")
        monkeypatch.setenv("TELEGRAM_ALLOWED_USERS", "123,456,789")
        cfg = load_config(PROJECT_ROOT)
        assert cfg.telegram_allowed_users == [123, 456, 789]

    def test_telegram_allowed_users_empty(self, monkeypatch):
        monkeypatch.setenv("LLM_PROVIDER", "gemini")
        monkeypatch.setenv("GEMINI_API_KEY", "key")
        monkeypatch.delenv("TELEGRAM_ALLOWED_USERS", raising=False)
        cfg = load_config(PROJECT_ROOT)
        assert cfg.telegram_allowed_users == []
