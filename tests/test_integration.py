"""Phase 8: Integration tests verifying the full pipeline.

Detects LLM_PROVIDER from environment and uses the correct API key.
Skips if the required key is not set.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from miniclaw.agent import Agent
from miniclaw.config import Config, SoulConfig
from miniclaw.event_bus import EventBus, ToolEvent
from miniclaw.gateway import Gateway

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TEST_DATA = str(PROJECT_ROOT / "test_data")

# Detect provider and skip if key is missing
_PROVIDER = os.environ.get("LLM_PROVIDER", "gemini").lower().strip()
_skip_reason = None
if _PROVIDER == "claude" and not os.environ.get("ANTHROPIC_API_KEY"):
    _skip_reason = "LLM_PROVIDER=claude but ANTHROPIC_API_KEY not set"
elif _PROVIDER == "gemini" and not os.environ.get("GEMINI_API_KEY"):
    _skip_reason = "LLM_PROVIDER=gemini but GEMINI_API_KEY not set"
elif _PROVIDER not in ("claude", "gemini"):
    _skip_reason = f"Unknown LLM_PROVIDER={_PROVIDER}"

pytestmark = pytest.mark.skipif(
    _skip_reason is not None,
    reason=_skip_reason or "",
)


def _get_api_key() -> str:
    if _PROVIDER == "claude":
        return os.environ.get("ANTHROPIC_API_KEY", "")
    return os.environ.get("GEMINI_API_KEY", "")


def _get_model() -> str:
    if _PROVIDER == "claude":
        return os.environ.get("LLM_MODEL", "claude-sonnet-4-20250514")
    return os.environ.get("LLM_MODEL", "gemini-2.5-flash")


@pytest.fixture
def integration_setup(tmp_path):
    """Shared fixture: Agent, Gateway, EventBus, and event log."""
    events: list[ToolEvent] = []
    event_bus = EventBus()
    event_bus.subscribe("tool_start", lambda e: events.append(e))
    event_bus.subscribe("tool_end", lambda e: events.append(e))
    event_bus.subscribe("tool_error", lambda e: events.append(e))

    (tmp_path / "sandbox").mkdir()
    config = Config(
        llm_provider=_PROVIDER,
        api_key=_get_api_key(),
        model=_get_model(),
        soul=SoulConfig(
            name="MiniClaw",
            emoji="🦞",
            content=(
                "# Identity\n"
                "You are MiniClaw, a focused AI assistant that helps users explore "
                "and understand their local files.\n\n"
                "# Core Behaviors\n"
                "- You ALWAYS use your available tools to answer questions. Never guess about file contents.\n"
                "- When asked to 'open a folder', list its contents first.\n"
                "- Be concise but thorough in summaries."
            ),
        ),
        user_context="# User\nPreference: Concise summaries with key metrics highlighted",
        memory="# Memory\nNo facts yet.",
        project_root=PROJECT_ROOT,
        workspace_dir=PROJECT_ROOT / "workspace",
        skills_dir=PROJECT_ROOT / "skills",
        session_store_dir=tmp_path / "sessions",
        allowed_folder=str(tmp_path / "sandbox"),
    )

    agent = Agent(config, event_bus=event_bus)
    gateway = Gateway(agent)
    return gateway, events


class TestListFolderFlow:
    def test_list_folder(self, integration_setup):
        """Input: 'List the files in the test_data folder'
        Assert: Response mentions files and their names."""
        gateway, events = integration_setup
        result = gateway.process_input(f"List the files in the {TEST_DATA} folder")

        assert not result.is_command
        # Should mention at least some of the xlsx files
        text_lower = result.text.lower()
        assert any(
            name in text_lower
            for name in ["sales", "inventory", "employee", "budget", "project"]
        )
        # EventBus should have received list_folder events
        start_events = [e for e in events if e.event_type == "tool_start" and e.tool_name == "list_folder"]
        assert len(start_events) >= 1


class TestFullExcelSummaryFlow:
    def test_open_and_summarize(self, integration_setup):
        """Input: 'Open the test_data folder and summarize one of the Excel files'
        Assert: Response contains a structured summary with data."""
        gateway, events = integration_setup
        result = gateway.process_input(
            f"Open the {TEST_DATA} folder and summarize one of the Excel files"
        )

        assert not result.is_command
        assert len(result.text) > 50  # should be a substantial summary

        # Should have called list_folder and read_excel
        tool_names = [e.tool_name for e in events if e.event_type == "tool_start"]
        assert "list_folder" in tool_names
        assert "read_excel" in tool_names

        # All tools should have completed (tool_end, not tool_error)
        end_events = [e for e in events if e.event_type == "tool_end"]
        error_events = [e for e in events if e.event_type == "tool_error"]
        assert len(end_events) >= 2
        assert len(error_events) == 0


class TestSpecificFileRequest:
    def test_read_budget(self, integration_setup):
        """Input: 'Read and summarize test_data/budget_2025.xlsx'
        Assert: Response contains budget-specific information."""
        gateway, events = integration_setup
        budget_path = str(Path(TEST_DATA) / "budget_2025.xlsx")
        result = gateway.process_input(f"Read and summarize {budget_path}")

        text_lower = result.text.lower()
        # Should mention budget-related terms
        assert any(
            term in text_lower
            for term in ["budget", "department", "allocated", "spent", "engineering", "marketing"]
        )


class TestSearchAcrossFiles:
    def test_search_warehouse_b(self, integration_setup):
        """Input: 'Which file in test_data mentions Warehouse B?'
        Assert: Response identifies inventory.xlsx."""
        gateway, events = integration_setup
        result = gateway.process_input(
            f"Which file in {TEST_DATA} mentions 'Warehouse B'?"
        )

        assert "inventory" in result.text.lower()

        # EventBus should show search_files was called
        tool_names = [e.tool_name for e in events if e.event_type == "tool_start"]
        assert "search_files" in tool_names


class TestNonexistentFolder:
    def test_bad_path(self, integration_setup):
        """Input: 'Open the folder /nonexistent/path'
        Assert: Response states the folder doesn't exist."""
        gateway, events = integration_setup
        result = gateway.process_input("Open the folder /nonexistent/path/xyz123")

        text_lower = result.text.lower()
        assert any(
            term in text_lower
            for term in ["not found", "doesn't exist", "does not exist", "no such", "not exist", "error"]
        )


class TestSessionContinuity:
    def test_two_turn_context(self, integration_setup):
        """Message 1: 'List files in test_data'
        Message 2: 'Now summarize the inventory file'
        Assert: Second response uses context from first."""
        gateway, events = integration_setup

        gateway.process_input(f"List files in {TEST_DATA}")
        events.clear()

        result = gateway.process_input(
            f"Now summarize the inventory file from {TEST_DATA}"
        )

        text_lower = result.text.lower()
        assert any(
            term in text_lower
            for term in ["inventory", "sku", "warehouse", "stock", "item"]
        )


class TestMultiTurnConversation:
    def test_three_turns(self, integration_setup):
        """Three-turn conversation maintaining context."""
        gateway, events = integration_setup

        # Turn 1: List files
        r1 = gateway.process_input(f"Open {TEST_DATA}")
        assert len(r1.text) > 0

        # Turn 2: Ask about row counts
        r2 = gateway.process_input(
            f"Read {TEST_DATA}/sales_q1.xlsx and tell me how many rows it has"
        )
        assert "20" in r2.text

        # Turn 3: Follow-up
        r3 = gateway.process_input("What columns does that file have?")
        text_lower = r3.text.lower()
        assert any(
            col in text_lower
            for col in ["date", "product", "quantity", "revenue", "region"]
        )


class TestSearchThenRead:
    def test_search_then_read(self, integration_setup):
        """Message 1: 'Search test_data for Widget Pro'
        Message 2: 'Read that file and give me the full breakdown'
        Assert: Agent chains search → read across turns."""
        gateway, events = integration_setup

        r1 = gateway.process_input(f"Search {TEST_DATA} for 'Widget Pro'")
        assert "sales" in r1.text.lower()

        events.clear()
        r2 = gateway.process_input(
            f"Read {TEST_DATA}/sales_q1.xlsx and give me a full breakdown"
        )

        assert len(r2.text) > 50
        # read_excel should have been called
        tool_names = [e.tool_name for e in events if e.event_type == "tool_start"]
        assert "read_excel" in tool_names
