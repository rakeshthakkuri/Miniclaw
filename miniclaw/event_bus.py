"""Pub/sub event bus for tool lifecycle events.

Decouples tool execution from display/logging. The agent fires events;
the CLI layer (or tests, or a future Telegram bot) subscribes and decides
how to render them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from collections import defaultdict
from typing import Callable


@dataclass
class ToolEvent:
    """Lightweight event emitted during tool execution."""

    event_type: str  # "tool_start" | "tool_end" | "tool_error"
    tool_name: str
    tool_input: dict
    result: str | None = None
    error: str | None = None
    duration_ms: float = 0.0


class EventBus:
    """Simple pub/sub for tool lifecycle events."""

    def __init__(self) -> None:
        self._subscribers: dict[str, list[Callable[[ToolEvent], None]]] = defaultdict(list)

    def subscribe(self, event_type: str, callback: Callable[[ToolEvent], None]) -> None:
        """Register a callback for a given event type."""
        self._subscribers[event_type].append(callback)

    def emit(self, event: ToolEvent) -> None:
        """Fire all callbacks registered for this event's type."""
        for callback in self._subscribers.get(event.event_type, []):
            callback(event)
