"""Tests for the path sandbox validator."""

import os
from pathlib import Path

import pytest

from miniclaw.path_validator import PathValidator, PathViolationError


@pytest.fixture
def sandbox(tmp_path):
    """Create a sandbox folder with a file inside."""
    allowed = tmp_path / "sandbox"
    allowed.mkdir()
    (allowed / "data.xlsx").write_text("fake excel")
    sub = allowed / "subdir"
    sub.mkdir()
    (sub / "nested.txt").write_text("nested file")
    return PathValidator(str(allowed))


class TestPathValidatorValid:
    def test_relative_path_resolves_to_sandbox(self, sandbox):
        result = sandbox.validate("data.xlsx")
        assert result == sandbox.allowed_folder / "data.xlsx"

    def test_absolute_path_inside_sandbox(self, sandbox):
        path = str(sandbox.allowed_folder / "data.xlsx")
        result = sandbox.validate(path)
        assert result == sandbox.allowed_folder / "data.xlsx"

    def test_sandbox_folder_itself(self, sandbox):
        result = sandbox.validate(str(sandbox.allowed_folder))
        assert result == sandbox.allowed_folder

    def test_subdirectory_inside_sandbox(self, sandbox):
        result = sandbox.validate("subdir/nested.txt")
        assert result == sandbox.allowed_folder / "subdir" / "nested.txt"

    def test_validate_str_returns_string(self, sandbox):
        result = sandbox.validate_str("data.xlsx")
        assert isinstance(result, str)
        assert result.endswith("data.xlsx")


class TestPathValidatorBlocked:
    def test_absolute_path_outside_sandbox(self, sandbox):
        with pytest.raises(PathViolationError, match="Access denied"):
            sandbox.validate("/etc/passwd")

    def test_path_traversal(self, sandbox):
        with pytest.raises(PathViolationError, match="Access denied"):
            sandbox.validate("../../etc/passwd")

    def test_double_traversal(self, sandbox):
        with pytest.raises(PathViolationError, match="Access denied"):
            sandbox.validate("subdir/../../etc/passwd")

    def test_home_expansion_outside(self, sandbox):
        # ~ expands to home dir, which is not inside the sandbox
        with pytest.raises(PathViolationError, match="Access denied"):
            sandbox.validate("~/not_in_sandbox.txt")

    def test_symlink_escape(self, sandbox, tmp_path):
        """Symlink inside sandbox pointing outside should be blocked."""
        outside_file = tmp_path / "secret.txt"
        outside_file.write_text("secret data")
        link = sandbox.allowed_folder / "escape_link.txt"
        link.symlink_to(outside_file)
        with pytest.raises(PathViolationError, match="Access denied"):
            sandbox.validate("escape_link.txt")


class TestToolsWithValidator:
    """Verify tools respect the validator."""

    def test_list_folder_blocked(self, sandbox):
        from miniclaw.tools.folder_tools import list_folder
        with pytest.raises(PathViolationError):
            list_folder("/etc", path_validator=sandbox)

    def test_list_folder_allowed(self, sandbox):
        from miniclaw.tools.folder_tools import list_folder
        result = list_folder(str(sandbox.allowed_folder), path_validator=sandbox)
        assert result["total_count"] >= 1

    def test_read_excel_blocked(self, sandbox):
        from miniclaw.tools.excel_tools import read_excel
        with pytest.raises(PathViolationError):
            read_excel("/etc/passwd", path_validator=sandbox)

    def test_search_files_blocked(self, sandbox):
        from miniclaw.tools.search_tools import search_files
        with pytest.raises(PathViolationError):
            search_files("/etc", "query", path_validator=sandbox)

    def test_tools_without_validator_still_work(self):
        """Backward compatibility: tools work without a validator."""
        from miniclaw.tools.folder_tools import list_folder

        project_root = Path(__file__).resolve().parent.parent
        result = list_folder(str(project_root / "test_data"))
        assert result["total_count"] == 5


class TestRegistryInjectsValidator:
    """Verify the ToolRegistry injects path_validator into tool_input."""

    def test_validator_injected_for_file_tools(self):
        import json
        from miniclaw.path_validator import PathValidator
        from miniclaw.tool_registry import ToolRegistry
        from miniclaw.skill_loader import load_skills

        project_root = Path(__file__).resolve().parent.parent
        validator = PathValidator(str(project_root / "test_data"))
        registry = ToolRegistry(path_validator=validator)

        from miniclaw.tools.folder_tools import list_folder
        skills = load_skills(project_root / "skills")
        lf_skill = next(s for s in skills if s.name == "list_folder")
        registry.register(lf_skill, list_folder)

        result_json = registry.execute("list_folder", {"folder_path": str(project_root / "test_data")})
        result = json.loads(result_json)
        assert result["total_count"] == 5

    def test_validator_blocks_bad_path_through_registry(self):
        import json
        from miniclaw.path_validator import PathValidator
        from miniclaw.tool_registry import ToolRegistry
        from miniclaw.skill_loader import load_skills

        project_root = Path(__file__).resolve().parent.parent
        validator = PathValidator(str(project_root / "test_data"))
        registry = ToolRegistry(path_validator=validator)

        from miniclaw.tools.folder_tools import list_folder
        skills = load_skills(project_root / "skills")
        lf_skill = next(s for s in skills if s.name == "list_folder")
        registry.register(lf_skill, list_folder)

        result_json = registry.execute("list_folder", {"folder_path": "/etc"})
        result = json.loads(result_json)
        assert "error" in result
        assert "PathViolationError" in result["error"]
