"""Maps skill names to executable Python functions.

Converts skill parameter definitions into provider-specific tool formats,
executes tools, and emits lifecycle events via the EventBus.
"""

from __future__ import annotations

import json
import time
from typing import Any, Callable

from miniclaw.event_bus import EventBus, ToolEvent
from miniclaw.skill_loader import Skill, SkillParameter


class ToolNotFoundError(Exception):
    """Raised when a requested tool is not registered."""


# Mapping from SKILL.md parameter types to JSON Schema types
_TYPE_MAP = {
    "string": "string",
    "integer": "integer",
    "number": "number",
    "boolean": "boolean",
}


class ToolRegistry:
    """Registry that maps skill names to executable Python functions.

    Converts skill parameter definitions into provider-specific tool formats
    and emits events on every tool execution via its EventBus.
    """

    # Tools that touch the filesystem and need path validation
    _FILE_TOOLS = frozenset({"list_folder", "read_excel", "search_files"})

    def __init__(
        self,
        event_bus: EventBus | None = None,
        path_validator: Any | None = None,
    ) -> None:
        self._tools: dict[str, Callable] = {}
        self._skills: dict[str, Skill] = {}
        self._event_bus = event_bus or EventBus()
        self._path_validator = path_validator

    @property
    def event_bus(self) -> EventBus:
        return self._event_bus

    def register(self, skill: Skill, func: Callable) -> None:
        """Register a tool function for a skill."""
        self._tools[skill.name] = func
        self._skills[skill.name] = skill

    def get_tool(self, skill_name: str) -> Callable:
        """Get the function for a registered skill.

        Raises:
            ToolNotFoundError: If the skill is not registered.
        """
        if skill_name not in self._tools:
            raise ToolNotFoundError(f"Tool not found: {skill_name}")
        return self._tools[skill_name]

    def to_tools(self, provider: str) -> list:
        """Return tool definitions in the format the active provider expects."""
        if provider == "claude":
            return self.to_anthropic_tools()
        if provider == "gemini":
            return self.to_gemini_tools()
        raise ValueError(f"Unknown provider: {provider}")

    def to_anthropic_tools(self) -> list[dict]:
        """Convert all registered skills into Anthropic API tool definitions."""
        tools: list[dict] = []
        for name, skill in self._skills.items():
            properties: dict[str, dict[str, str]] = {}
            required: list[str] = []

            for param in skill.parameters:
                properties[param.name] = {
                    "type": _TYPE_MAP.get(param.type, "string"),
                    "description": param.description,
                }
                if param.required:
                    required.append(param.name)

            tools.append({
                "name": skill.name,
                "description": skill.description,
                "input_schema": {
                    "type": "object",
                    "properties": properties,
                    "required": required,
                },
            })
        return tools

    def to_gemini_tools(self) -> list:
        """Convert all registered skills into Gemini FunctionDeclaration objects.

        Returns a list with a single ``types.Tool`` containing all function
        declarations — Gemini expects tools as a list of Tool objects,
        each containing one or more function declarations.
        """
        from google.genai import types

        declarations = []
        for name, skill in self._skills.items():
            properties: dict[str, dict[str, str]] = {}
            required: list[str] = []

            for param in skill.parameters:
                properties[param.name] = {
                    "type": _TYPE_MAP.get(param.type, "string"),
                    "description": param.description,
                }
                if param.required:
                    required.append(param.name)

            decl = types.FunctionDeclaration(
                name=name,
                description=skill.description,
                parameters_json_schema={
                    "type": "object",
                    "properties": properties,
                    "required": required,
                },
            )
            declarations.append(decl)

        return [types.Tool(function_declarations=declarations)]

    def execute(self, tool_name: str, tool_input: dict) -> str:
        """Execute a registered tool and return the JSON result string.

        Emits tool_start, tool_end, or tool_error events via the EventBus.

        Raises:
            ToolNotFoundError: If the tool is not registered.
        """
        if tool_name not in self._tools:
            raise ToolNotFoundError(f"Tool not found: {tool_name}")

        # Emit start event
        self._event_bus.emit(ToolEvent(
            event_type="tool_start",
            tool_name=tool_name,
            tool_input=tool_input,
        ))

        # Inject path validator for file-touching tools
        if self._path_validator and tool_name in self._FILE_TOOLS:
            tool_input = {**tool_input, "path_validator": self._path_validator}

        start = time.perf_counter()
        try:
            func = self._tools[tool_name]
            result = func(**tool_input)
            duration_ms = (time.perf_counter() - start) * 1000
            result_json = json.dumps(result, default=str)

            self._event_bus.emit(ToolEvent(
                event_type="tool_end",
                tool_name=tool_name,
                tool_input=tool_input,
                result=result_json,
                duration_ms=duration_ms,
            ))

            return result_json

        except Exception as e:
            duration_ms = (time.perf_counter() - start) * 1000
            error_msg = f"{type(e).__name__}: {e}"

            self._event_bus.emit(ToolEvent(
                event_type="tool_error",
                tool_name=tool_name,
                tool_input=tool_input,
                error=error_msg,
                duration_ms=duration_ms,
            ))

            # Return error as JSON so the LLM can handle it gracefully
            return json.dumps({"error": error_msg})
