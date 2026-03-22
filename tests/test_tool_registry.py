"""Phase 3 tests: tool implementations, registry, and event bus."""

import json
from pathlib import Path

import pytest

from miniclaw.event_bus import EventBus, ToolEvent
from miniclaw.skill_loader import Skill, SkillParameter, load_skills
from miniclaw.tool_registry import ToolRegistry, ToolNotFoundError
from miniclaw.tools.folder_tools import list_folder
from miniclaw.tools.excel_tools import read_excel
from miniclaw.tools.search_tools import search_files

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TEST_DATA = str(PROJECT_ROOT / "test_data")
SKILLS_DIR = PROJECT_ROOT / "skills"


# ── Tool implementation tests ──────────────────────────────────────────


class TestListFolder:
    def test_lists_test_data(self):
        result = list_folder(TEST_DATA)
        assert result["total_count"] == 5
        assert result["excel_count"] == 5

    def test_all_typed_as_xlsx(self):
        result = list_folder(TEST_DATA)
        for f in result["files"]:
            assert f["type"] == "xlsx"

    def test_file_names(self):
        result = list_folder(TEST_DATA)
        names = {f["name"] for f in result["files"]}
        assert "sales_q1.xlsx" in names
        assert "inventory.xlsx" in names

    def test_file_sizes_positive(self):
        result = list_folder(TEST_DATA)
        for f in result["files"]:
            assert f["size_bytes"] > 0

    def test_nonexistent_folder(self):
        with pytest.raises(FileNotFoundError):
            list_folder("/nonexistent/path/xyz")

    def test_not_a_directory(self):
        with pytest.raises(NotADirectoryError):
            list_folder(str(Path(TEST_DATA) / "sales_q1.xlsx"))


class TestReadExcel:
    def test_read_sales_q1(self):
        result = read_excel(str(Path(TEST_DATA) / "sales_q1.xlsx"))
        assert result["total_rows"] == 20
        assert result["total_columns"] == 5
        assert "Date" in result["headers"]
        assert "Revenue" in result["headers"]

    def test_read_with_max_rows(self):
        result = read_excel(str(Path(TEST_DATA) / "sales_q1.xlsx"), max_rows=5)
        assert len(result["rows"]) == 5

    def test_read_inventory(self):
        result = read_excel(str(Path(TEST_DATA) / "inventory.xlsx"))
        assert result["total_rows"] == 15
        assert "SKU" in result["headers"]

    def test_sheet_name_present(self):
        result = read_excel(str(Path(TEST_DATA) / "sales_q1.xlsx"))
        assert result["sheet_name"] is not None

    def test_nonexistent_file(self):
        with pytest.raises(FileNotFoundError):
            read_excel("/nonexistent/file.xlsx")


class TestSearchFiles:
    def test_search_widget(self):
        result = search_files(TEST_DATA, "Widget")
        assert result["total_matches"] > 0
        file_names = [m["file"] for m in result["matches"]]
        assert "sales_q1.xlsx" in file_names

    def test_search_warehouse_b(self):
        result = search_files(TEST_DATA, "Warehouse B")
        assert result["total_matches"] > 0
        file_names = [m["file"] for m in result["matches"]]
        assert "inventory.xlsx" in file_names

    def test_search_no_matches(self):
        result = search_files(TEST_DATA, "zzz_nonexistent_term_zzz")
        assert result["total_matches"] == 0

    def test_search_case_insensitive(self):
        result1 = search_files(TEST_DATA, "widget")
        result2 = search_files(TEST_DATA, "WIDGET")
        assert result1["total_matches"] == result2["total_matches"]

    def test_files_searched_count(self):
        result = search_files(TEST_DATA, "anything")
        assert result["files_searched"] == 5

    def test_nonexistent_folder(self):
        with pytest.raises(FileNotFoundError):
            search_files("/nonexistent/path", "query")


# ── EventBus tests ─────────────────────────────────────────────────────


class TestEventBus:
    def test_subscribe_and_emit(self):
        bus = EventBus()
        received = []
        bus.subscribe("tool_start", lambda e: received.append(e))
        event = ToolEvent(event_type="tool_start", tool_name="test", tool_input={})
        bus.emit(event)
        assert len(received) == 1
        assert received[0].tool_name == "test"

    def test_unsubscribed_type_not_fired(self):
        bus = EventBus()
        received = []
        bus.subscribe("tool_start", lambda e: received.append(e))
        event = ToolEvent(event_type="tool_end", tool_name="test", tool_input={})
        bus.emit(event)
        assert len(received) == 0

    def test_multiple_subscribers(self):
        bus = EventBus()
        received_a = []
        received_b = []
        bus.subscribe("tool_end", lambda e: received_a.append(e))
        bus.subscribe("tool_end", lambda e: received_b.append(e))
        event = ToolEvent(event_type="tool_end", tool_name="x", tool_input={})
        bus.emit(event)
        assert len(received_a) == 1
        assert len(received_b) == 1

    def test_different_event_types_independent(self):
        bus = EventBus()
        starts = []
        errors = []
        bus.subscribe("tool_start", lambda e: starts.append(e))
        bus.subscribe("tool_error", lambda e: errors.append(e))
        bus.emit(ToolEvent(event_type="tool_start", tool_name="a", tool_input={}))
        bus.emit(ToolEvent(event_type="tool_error", tool_name="b", tool_input={}, error="fail"))
        assert len(starts) == 1
        assert len(errors) == 1
        assert starts[0].tool_name == "a"
        assert errors[0].tool_name == "b"


# ── ToolRegistry tests ─────────────────────────────────────────────────


def _build_registry() -> ToolRegistry:
    """Helper: build a registry with all 3 real skills and tools."""
    bus = EventBus()
    registry = ToolRegistry(event_bus=bus)
    skills = load_skills(SKILLS_DIR)
    tool_map = {
        "list_folder": list_folder,
        "read_excel": read_excel,
        "search_files": search_files,
    }
    for skill in skills:
        registry.register(skill, tool_map[skill.name])
    return registry


class TestToolRegistryAnthropic:
    def test_to_anthropic_tools_count(self):
        registry = _build_registry()
        tools = registry.to_anthropic_tools()
        assert len(tools) == 3

    def test_to_anthropic_tools_schema(self):
        registry = _build_registry()
        tools = registry.to_anthropic_tools()
        lf = next(t for t in tools if t["name"] == "list_folder")
        assert lf["description"]
        assert lf["input_schema"]["type"] == "object"
        assert "folder_path" in lf["input_schema"]["properties"]
        assert "folder_path" in lf["input_schema"]["required"]

    def test_to_anthropic_tools_optional_param(self):
        registry = _build_registry()
        tools = registry.to_anthropic_tools()
        re = next(t for t in tools if t["name"] == "read_excel")
        assert "file_path" in re["input_schema"]["required"]
        assert "max_rows" not in re["input_schema"]["required"]

    def test_to_tools_claude(self):
        registry = _build_registry()
        tools = registry.to_tools("claude")
        assert len(tools) == 3
        assert "input_schema" in tools[0]

    def test_to_tools_unknown_raises(self):
        registry = _build_registry()
        with pytest.raises(ValueError, match="Unknown provider"):
            registry.to_tools("gpt")


class TestToolRegistryGemini:
    def test_to_gemini_tools_returns_tool_list(self):
        from google.genai import types

        registry = _build_registry()
        tools = registry.to_gemini_tools()
        assert len(tools) == 1  # single Tool wrapping all declarations
        assert isinstance(tools[0], types.Tool)

    def test_to_gemini_tools_has_three_declarations(self):
        registry = _build_registry()
        tools = registry.to_gemini_tools()
        declarations = tools[0].function_declarations
        assert len(declarations) == 3

    def test_to_gemini_tools_declaration_names(self):
        registry = _build_registry()
        tools = registry.to_gemini_tools()
        names = {d.name for d in tools[0].function_declarations}
        assert names == {"list_folder", "read_excel", "search_files"}

    def test_to_gemini_tools_schema_content(self):
        registry = _build_registry()
        tools = registry.to_gemini_tools()
        decls = {d.name: d for d in tools[0].function_declarations}
        lf = decls["list_folder"]
        assert lf.description
        schema = lf.parameters_json_schema
        assert schema["type"] == "object"
        assert "folder_path" in schema["properties"]
        assert "folder_path" in schema["required"]

    def test_to_gemini_tools_optional_param(self):
        registry = _build_registry()
        tools = registry.to_gemini_tools()
        decls = {d.name: d for d in tools[0].function_declarations}
        re = decls["read_excel"]
        schema = re.parameters_json_schema
        assert "file_path" in schema["required"]
        assert "max_rows" not in schema["required"]
        assert "max_rows" in schema["properties"]

    def test_to_tools_gemini(self):
        from google.genai import types
        registry = _build_registry()
        tools = registry.to_tools("gemini")
        assert len(tools) == 1
        assert isinstance(tools[0], types.Tool)

    def test_execute_returns_json(self):
        registry = _build_registry()
        result_json = registry.execute("list_folder", {"folder_path": TEST_DATA})
        result = json.loads(result_json)
        assert result["total_count"] == 5

    def test_execute_nonexistent_tool(self):
        registry = _build_registry()
        with pytest.raises(ToolNotFoundError):
            registry.execute("nonexistent_tool", {})

    def test_execute_bad_path_returns_error_json(self):
        registry = _build_registry()
        result_json = registry.execute("list_folder", {"folder_path": "/bad/path"})
        result = json.loads(result_json)
        assert "error" in result

    def test_get_tool(self):
        registry = _build_registry()
        func = registry.get_tool("list_folder")
        assert callable(func)

    def test_get_tool_not_found(self):
        registry = _build_registry()
        with pytest.raises(ToolNotFoundError):
            registry.get_tool("nope")


class TestRegistryEvents:
    def test_tool_start_event(self):
        registry = _build_registry()
        events = []
        registry.event_bus.subscribe("tool_start", lambda e: events.append(e))
        registry.execute("list_folder", {"folder_path": TEST_DATA})
        assert len(events) == 1
        assert events[0].tool_name == "list_folder"
        assert events[0].tool_input == {"folder_path": TEST_DATA}

    def test_tool_end_event(self):
        registry = _build_registry()
        events = []
        registry.event_bus.subscribe("tool_end", lambda e: events.append(e))
        registry.execute("list_folder", {"folder_path": TEST_DATA})
        assert len(events) == 1
        assert events[0].duration_ms > 0
        assert events[0].result is not None
        result = json.loads(events[0].result)
        assert result["total_count"] == 5

    def test_tool_error_event(self):
        registry = _build_registry()
        events = []
        registry.event_bus.subscribe("tool_error", lambda e: events.append(e))
        registry.execute("list_folder", {"folder_path": "/nonexistent/xyz"})
        assert len(events) == 1
        assert "FileNotFoundError" in events[0].error
        assert events[0].duration_ms >= 0

    def test_full_lifecycle(self):
        registry = _build_registry()
        all_events = []
        registry.event_bus.subscribe("tool_start", lambda e: all_events.append(e))
        registry.event_bus.subscribe("tool_end", lambda e: all_events.append(e))
        registry.execute("read_excel", {
            "file_path": str(Path(TEST_DATA) / "sales_q1.xlsx"),
        })
        assert len(all_events) == 2
        assert all_events[0].event_type == "tool_start"
        assert all_events[1].event_type == "tool_end"
