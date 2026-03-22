"""Session manager and message router.

The Gateway manages sessions and routes messages to the Agent. It handles
slash commands (/status, /clear, /skills, /memory, /help, /quit) and delegates
all other input to the agent for processing through the ReAct loop.

This mirrors OpenClaw's Gateway daemon — the control plane that receives messages
from channels, binds them to sessions, and routes them to the agent runtime.
"""

from __future__ import annotations

import logging
from typing import Any

from miniclaw.agent import Agent
from miniclaw.config import Config
from miniclaw.event_bus import EventBus
from miniclaw.llm_provider import LLMError

logger = logging.getLogger(__name__)


class CommandResult:
    """Result from processing a user input through the gateway."""

    def __init__(
        self,
        text: str,
        is_command: bool = False,
        should_quit: bool = False,
    ) -> None:
        self.text = text
        self.is_command = is_command
        self.should_quit = should_quit


class Gateway:
    """Session manager and message router.

    Responsibilities:
        - Create/load/manage sessions
        - Route messages to the Agent
        - Handle special slash commands
    """

    def __init__(self, agent: Agent, session_id: str | None = None) -> None:
        self._agent = agent
        self._session_id = session_id or Agent.new_session_id()

    @property
    def session_id(self) -> str:
        return self._session_id

    @property
    def agent(self) -> Agent:
        return self._agent

    def process_input(self, user_input: str) -> CommandResult:
        """Process user input — either a slash command or a message for the agent.

        Returns:
            A CommandResult with the response text and metadata.
        """
        stripped = user_input.strip()

        if not stripped:
            return CommandResult(text="", is_command=False)

        # Check for slash commands
        if stripped.startswith("/"):
            return self._handle_command(stripped)

        # Route to agent
        return self._route_to_agent(stripped)

    def _handle_command(self, command: str) -> CommandResult:
        """Dispatch a slash command."""
        cmd = command.lower().split()[0]
        handlers = {
            "/status": self._cmd_status,
            "/clear": self._cmd_clear,
            "/skills": self._cmd_skills,
            "/memory": self._cmd_memory,
            "/help": self._cmd_help,
            "/quit": self._cmd_quit,
        }

        handler = handlers.get(cmd)
        if handler is None:
            return CommandResult(
                text=f"Unknown command: {cmd}\nType /help for available commands.",
                is_command=True,
            )

        return handler()

    def process_input_for_session(self, user_input: str, session_id: str) -> CommandResult:
        """Process input for an arbitrary session ID (used by Telegram channel)."""
        stripped = user_input.strip()
        if not stripped:
            return CommandResult(text="", is_command=False)

        if stripped.startswith("/"):
            # Handle slash commands with the given session_id
            saved = self._session_id
            self._session_id = session_id
            result = self._handle_command(stripped)
            self._session_id = saved
            return result

        try:
            response = self._agent.handle_message(stripped, session_id)
            return CommandResult(text=response, is_command=False)
        except LLMError as e:
            return CommandResult(text=f"LLM Error: {e}", is_command=False)
        except Exception as e:
            logger.exception("Unexpected error processing message")
            return CommandResult(text=f"Error: {type(e).__name__}: {e}", is_command=False)

    def _route_to_agent(self, message: str) -> CommandResult:
        """Send a message to the agent and return its response."""
        try:
            response = self._agent.handle_message(message, self._session_id)
            return CommandResult(text=response, is_command=False)
        except LLMError as e:
            return CommandResult(
                text=f"LLM Error: {e}",
                is_command=False,
            )
        except Exception as e:
            logger.exception("Unexpected error processing message")
            return CommandResult(
                text=f"Error: {type(e).__name__}: {e}",
                is_command=False,
            )

    def _cmd_status(self) -> CommandResult:
        """Show current session info."""
        session = self._agent._load_session(self._session_id)
        msg_count = len(session.get("messages", []))
        model = self._agent.llm.model
        created = session.get("created_at", "unknown")
        provider = self._agent.llm.provider_name
        text = (
            f"Session: {self._session_id} | "
            f"Messages: {msg_count} | "
            f"Provider: {provider} | "
            f"Model: {model} | "
            f"Created: {created}"
        )
        return CommandResult(text=text, is_command=True)

    def _cmd_clear(self) -> CommandResult:
        """Clear current session history."""
        session = self._agent._load_session(self._session_id)
        session["messages"] = []
        self._agent._save_session(self._session_id, session)
        return CommandResult(
            text="Session history cleared.",
            is_command=True,
        )

    def _cmd_skills(self) -> CommandResult:
        """List all loaded skills."""
        skills = self._agent.skills
        if not skills:
            return CommandResult(text="No skills loaded.", is_command=True)

        lines = ["Loaded skills:"]
        for skill in skills:
            params = ", ".join(p.name for p in skill.parameters)
            lines.append(f"  - {skill.name}({params}) — {skill.description}")
        return CommandResult(text="\n".join(lines), is_command=True)

    def _cmd_memory(self) -> CommandResult:
        """Show contents of MEMORY.md."""
        memory_path = self._agent._config.workspace_dir / "MEMORY.md"
        if memory_path.is_file():
            content = memory_path.read_text(encoding="utf-8").strip()
            return CommandResult(text=content, is_command=True)
        return CommandResult(text="No memory file found.", is_command=True)

    def _cmd_help(self) -> CommandResult:
        """Show available commands."""
        text = (
            "Available commands:\n"
            "  /status  — Show current session info\n"
            "  /clear   — Clear session history\n"
            "  /skills  — List loaded skills\n"
            "  /memory  — Show long-term memory\n"
            "  /help    — Show this help message\n"
            "  /quit    — Exit MiniClaw"
        )
        return CommandResult(text=text, is_command=True)

    def _cmd_quit(self) -> CommandResult:
        """Signal to exit MiniClaw."""
        return CommandResult(
            text="Goodbye! Session saved.",
            is_command=True,
            should_quit=True,
        )
