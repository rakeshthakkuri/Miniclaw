"""Tests for the Telegram channel (all mocked, no real Telegram or API key)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from miniclaw.channels.telegram_channel import TelegramChannel
from miniclaw.config import Config, SoulConfig

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _make_config(
    tmp_path: Path,
    allowed_users: list[int] | None = None,
    bot_token: str = "fake-token",
) -> Config:
    return Config(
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
        allowed_folder=str(tmp_path / "sandbox"),
        telegram_bot_token=bot_token,
        telegram_allowed_users=allowed_users if allowed_users is not None else [12345],
    )


def _make_update(user_id: int, text: str) -> MagicMock:
    """Create a mock Telegram Update."""
    update = MagicMock()
    update.effective_user = MagicMock(id=user_id, first_name="Test")
    update.message = AsyncMock()
    update.message.text = text
    update.message.reply_text = AsyncMock()
    update.message.chat = AsyncMock()
    update.message.chat.send_action = AsyncMock()
    return update


@pytest.fixture
def channel(tmp_path):
    sandbox = tmp_path / "sandbox"
    sandbox.mkdir()
    config = _make_config(tmp_path)
    agent = MagicMock()
    gateway = MagicMock()
    return TelegramChannel(config, agent, gateway)


class TestAllowlist:
    def test_allowed_user(self, channel):
        assert channel._is_allowed(12345) is True

    def test_blocked_user(self, channel):
        assert channel._is_allowed(99999) is False

    def test_empty_allowlist_blocks_all(self, tmp_path):
        config = _make_config(tmp_path, allowed_users=[])
        ch = TelegramChannel(config, MagicMock(), MagicMock())
        assert ch._is_allowed(12345) is False


class TestSessionId:
    def test_stable_per_user(self, channel):
        assert channel._session_id(12345) == "telegram_12345"
        assert channel._session_id(67890) == "telegram_67890"

    def test_different_users_different_sessions(self, channel):
        assert channel._session_id(1) != channel._session_id(2)


class TestHandleMessage:
    @pytest.mark.asyncio
    async def test_allowed_user_gets_response(self, channel):
        channel._agent.handle_message = MagicMock(return_value="Found 5 files.")
        update = _make_update(12345, "List files")
        await channel._handle_message(update, MagicMock())
        update.message.reply_text.assert_awaited_once_with("Found 5 files.")

    @pytest.mark.asyncio
    async def test_blocked_user_gets_rejection(self, channel):
        update = _make_update(99999, "List files")
        await channel._handle_message(update, MagicMock())
        update.message.reply_text.assert_awaited_once()
        reply = update.message.reply_text.call_args[0][0]
        assert "not authorized" in reply.lower()

    @pytest.mark.asyncio
    async def test_agent_error_sends_friendly_message(self, channel):
        channel._agent.handle_message = MagicMock(side_effect=RuntimeError("boom"))
        update = _make_update(12345, "Do something")
        await channel._handle_message(update, MagicMock())
        reply = update.message.reply_text.call_args[0][0]
        assert "something went wrong" in reply.lower()

    @pytest.mark.asyncio
    async def test_long_response_splits(self, channel):
        long_text = "x" * 8000
        channel._agent.handle_message = MagicMock(return_value=long_text)
        update = _make_update(12345, "Generate long text")
        await channel._handle_message(update, MagicMock())
        assert update.message.reply_text.await_count == 2

    @pytest.mark.asyncio
    async def test_typing_indicator_sent(self, channel):
        channel._agent.handle_message = MagicMock(return_value="ok")
        update = _make_update(12345, "hi")
        await channel._handle_message(update, MagicMock())
        update.message.chat.send_action.assert_awaited_once_with("typing")


class TestHandleCommand:
    @pytest.mark.asyncio
    async def test_slash_command_routes_to_gateway(self, channel):
        channel._gateway.process_input_for_session = MagicMock(
            return_value=MagicMock(text="Session: telegram_12345 | Messages: 0")
        )
        update = _make_update(12345, "/status")
        await channel._handle_command(update, MagicMock())
        channel._gateway.process_input_for_session.assert_called_once()
        update.message.reply_text.assert_awaited_once()


class TestStart:
    @pytest.mark.asyncio
    async def test_start_allowed(self, channel):
        update = _make_update(12345, "/start")
        await channel._handle_start(update, MagicMock())
        reply = update.message.reply_text.call_args[0][0]
        assert "MiniClaw" in reply

    @pytest.mark.asyncio
    async def test_start_blocked(self, channel):
        update = _make_update(99999, "/start")
        await channel._handle_start(update, MagicMock())
        reply = update.message.reply_text.call_args[0][0]
        assert "not authorized" in reply.lower()


class TestRunValidation:
    def test_run_without_token_raises(self, tmp_path):
        config = _make_config(tmp_path, bot_token=None)
        # Override after creation since dataclass sets it
        config.telegram_bot_token = None
        ch = TelegramChannel(config, MagicMock(), MagicMock())
        with pytest.raises(ValueError, match="TELEGRAM_BOT_TOKEN"):
            ch.run()
