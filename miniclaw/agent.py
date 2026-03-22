"""ReAct agent loop and context assembly.

The central agent that ties everything together: loads workspace files and skills,
assembles context into a system prompt, orchestrates the ReAct loop via the
provider interface, and persists session history to disk.

agent.py never imports an LLM SDK directly — it uses BaseLLMProvider.
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from miniclaw.config import Config
from miniclaw.event_bus import EventBus
from miniclaw.llm_provider import BaseLLMProvider, get_provider
from miniclaw.path_validator import PathValidator
from miniclaw.skill_loader import Skill, load_skills, format_for_prompt
from miniclaw.tool_registry import ToolRegistry
from miniclaw.tools.folder_tools import list_folder
from miniclaw.tools.excel_tools import read_excel
from miniclaw.tools.search_tools import search_files

logger = logging.getLogger(__name__)

_TOOL_IMPLEMENTATIONS: dict[str, Any] = {
    "list_folder": list_folder,
    "read_excel": read_excel,
    "search_files": search_files,
}

SYSTEM_PROMPT_TEMPLATE = """\
{soul_content}

# User Context
{user_content}

# Available Skills
{skills_formatted}

# Memory
{memory_content}

# Current Time
{current_time}

# Instructions
Use your tools to help the user. Always call tools rather than guessing.
When you use a tool, explain briefly what you're doing and why.
After completing the task, provide a clear, helpful response.\
"""


class Agent:
    """The core agent that assembles context and orchestrates the ReAct loop."""

    def __init__(
        self,
        config: Config,
        event_bus: EventBus | None = None,
    ) -> None:
        self._config = config
        self._event_bus = event_bus or EventBus()

        # Load skills
        self._skills = load_skills(config.skills_dir)

        # Build path validator and tool registry
        self._path_validator = PathValidator(config.allowed_folder)
        self._registry = ToolRegistry(
            event_bus=self._event_bus,
            path_validator=self._path_validator,
        )
        for skill in self._skills:
            func = _TOOL_IMPLEMENTATIONS.get(skill.name)
            if func is not None:
                self._registry.register(skill, func)
            else:
                logger.warning("No implementation for skill: %s", skill.name)

        # Initialize LLM provider via factory
        self._llm = get_provider(config)

        # Ensure session store directory exists
        config.session_store_dir.mkdir(parents=True, exist_ok=True)

    @property
    def skills(self) -> list[Skill]:
        return self._skills

    @property
    def registry(self) -> ToolRegistry:
        return self._registry

    @property
    def llm(self) -> BaseLLMProvider:
        return self._llm

    def handle_message(self, user_message: str, session_id: str) -> str:
        """Process a user message through the full agent pipeline."""
        # 1. Assemble system prompt
        system_prompt = self._assemble_system_prompt()

        # 2. Load session history
        session = self._load_session(session_id)
        messages = self._llm.deserialize_messages(session.get("messages", []))

        # 3. Append user message in provider's format
        messages.append(self._llm.create_user_message(user_message))

        # 4. Get tools in provider's format
        tools = self._registry.to_tools(self._config.llm_provider)

        # 5. Run ReAct loop
        response_text, updated_messages = self._llm.run_agent_turn(
            system_prompt=system_prompt,
            messages=messages,
            tools=tools,
            tool_executor=self._registry.execute,
        )

        # 6. Save updated session
        session["messages"] = self._llm.serialize_messages(updated_messages)
        session["updated_at"] = datetime.now(timezone.utc).isoformat()
        self._save_session(session_id, session)

        return response_text

    def _assemble_system_prompt(self) -> str:
        memory_content = ""
        memory_path = self._config.workspace_dir / "MEMORY.md"
        if memory_path.is_file():
            memory_content = memory_path.read_text(encoding="utf-8")

        return SYSTEM_PROMPT_TEMPLATE.format(
            soul_content=self._config.soul.content,
            user_content=self._config.user_context,
            skills_formatted=format_for_prompt(self._skills),
            memory_content=memory_content,
            current_time=datetime.now(timezone.utc).isoformat(),
        )

    def _session_path(self, session_id: str) -> Path:
        return self._config.session_store_dir / f"{session_id}.json"

    def _load_session(self, session_id: str) -> dict:
        path = self._session_path(session_id)
        if path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, dict) and "messages" in data:
                    return data
            except (json.JSONDecodeError, OSError) as e:
                logger.warning("Corrupt session %s, starting fresh: %s", session_id, e)

        return {
            "session_id": session_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "messages": [],
        }

    def _save_session(self, session_id: str, session: dict) -> None:
        path = self._session_path(session_id)
        try:
            path.write_text(
                json.dumps(session, indent=2, default=str),
                encoding="utf-8",
            )
        except OSError as e:
            logger.error("Failed to save session %s: %s", session_id, e)

    @staticmethod
    def new_session_id() -> str:
        return uuid.uuid4().hex[:8]
