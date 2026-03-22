"""Telegram channel for MiniClaw.

python-telegram-bot is async; our Agent is sync. Bridge via asyncio.to_thread().
Each Telegram user gets their own session keyed by user ID.
Only users in TELEGRAM_ALLOWED_USERS can interact.
"""

from __future__ import annotations

import asyncio
import logging

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)
from telegram.request import HTTPXRequest

from miniclaw.agent import Agent
from miniclaw.config import Config
from miniclaw.gateway import Gateway

logger = logging.getLogger(__name__)


class TelegramChannel:
    """Telegram bot channel — routes messages to the same Agent as the CLI."""

    def __init__(self, config: Config, agent: Agent, gateway: Gateway) -> None:
        self._config = config
        self._agent = agent
        self._gateway = gateway
        self._allowed_users: set[int] = set(config.telegram_allowed_users)

    def _is_allowed(self, user_id: int) -> bool:
        if not self._allowed_users:
            return False
        return user_id in self._allowed_users

    @staticmethod
    def _session_id(user_id: int) -> str:
        return f"telegram_{user_id}"

    async def _handle_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        user = update.effective_user
        if not self._is_allowed(user.id):
            await update.message.reply_text("Sorry, you're not authorized to use this bot.")
            return
        await update.message.reply_text(
            f"🦞 Hi {user.first_name}! I'm MiniClaw.\n\n"
            f"I can explore and summarize files in your designated folder.\n"
            f"Just send me a message like:\n"
            f"  'List the files'\n"
            f"  'Summarize sales_q1.xlsx'\n"
            f"  'Search for Widget Pro'\n\n"
            f"Commands: /status /clear /skills /help"
        )

    async def _handle_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        user = update.effective_user
        if not self._is_allowed(user.id):
            return
        command = update.message.text.strip()
        session_id = self._session_id(user.id)
        result = self._gateway.process_input_for_session(command, session_id)
        if result.text:
            await update.message.reply_text(result.text)

    async def _handle_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        user = update.effective_user
        if not self._is_allowed(user.id):
            await update.message.reply_text("Sorry, you're not authorized to use this bot.")
            return

        user_text = update.message.text.strip()
        if not user_text:
            return

        session_id = self._session_id(user.id)
        await update.message.chat.send_action("typing")

        try:
            response = await asyncio.to_thread(
                self._agent.handle_message, user_text, session_id
            )
            # Telegram 4096 char limit
            for i in range(0, max(len(response), 1), 4096):
                await update.message.reply_text(response[i:i + 4096])
        except Exception as e:
            logger.exception("Error processing Telegram message")
            await update.message.reply_text(f"Sorry, something went wrong: {str(e)[:200]}")

    def run(self) -> None:
        """Start the Telegram bot polling loop (blocking)."""
        if not self._config.telegram_bot_token:
            raise ValueError(
                "TELEGRAM_BOT_TOKEN not set. "
                "Create a bot with @BotFather and add the token to .env"
            )

        request = HTTPXRequest(
            connect_timeout=20.0,
            read_timeout=30.0,
            write_timeout=30.0,
            pool_timeout=10.0,
        )
        app = (
            Application.builder()
            .token(self._config.telegram_bot_token)
            .request(request)
            .build()
        )

        app.add_handler(CommandHandler("start", self._handle_start))
        app.add_handler(CommandHandler("status", self._handle_command))
        app.add_handler(CommandHandler("clear", self._handle_command))
        app.add_handler(CommandHandler("skills", self._handle_command))
        app.add_handler(CommandHandler("help", self._handle_command))
        app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self._handle_message))

        logger.info(
            "MiniClaw Telegram bot starting. Allowed users: %s. Sandbox: %s",
            self._allowed_users, self._config.allowed_folder,
        )
        print(
            f"🦞 MiniClaw Telegram bot is running!\n"
            f"   Sandbox folder: {self._config.allowed_folder}\n"
            f"   Allowed users: {self._allowed_users}\n"
            f"   Press Ctrl+C to stop."
        )

        app.run_polling()
