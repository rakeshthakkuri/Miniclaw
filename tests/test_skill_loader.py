"""Phase 2 tests: skill discovery, parsing, and prompt formatting."""

import textwrap
from pathlib import Path

import pytest

from miniclaw.skill_loader import (
    Skill,
    SkillParameter,
    load_skills,
    format_for_prompt,
    _parse_skill_md,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = PROJECT_ROOT / "skills"


class TestLoadSkills:
    def test_discovers_three_skills(self):
        skills = load_skills(SKILLS_DIR)
        assert len(skills) == 3

    def test_skill_names(self):
        skills = load_skills(SKILLS_DIR)
        names = {s.name for s in skills}
        assert names == {"list_folder", "read_excel", "search_files"}

    def test_list_folder_description(self):
        skills = load_skills(SKILLS_DIR)
        lf = next(s for s in skills if s.name == "list_folder")
        assert "List all files" in lf.description

    def test_list_folder_parameters(self):
        skills = load_skills(SKILLS_DIR)
        lf = next(s for s in skills if s.name == "list_folder")
        assert len(lf.parameters) == 1
        assert lf.parameters[0].name == "folder_path"
        assert lf.parameters[0].type == "string"
        assert lf.parameters[0].required is True

    def test_read_excel_parameters(self):
        skills = load_skills(SKILLS_DIR)
        re = next(s for s in skills if s.name == "read_excel")
        assert len(re.parameters) == 2
        names = [p.name for p in re.parameters]
        assert "file_path" in names
        assert "max_rows" in names
        optional = next(p for p in re.parameters if p.name == "max_rows")
        assert optional.required is False
        assert optional.type == "integer"

    def test_search_files_parameters(self):
        skills = load_skills(SKILLS_DIR)
        sf = next(s for s in skills if s.name == "search_files")
        assert len(sf.parameters) == 3
        required = [p for p in sf.parameters if p.required]
        assert len(required) == 2

    def test_instructions_loaded(self):
        skills = load_skills(SKILLS_DIR)
        for skill in skills:
            assert "# Instructions" in skill.instructions
            assert len(skill.instructions) > 50

    def test_skill_paths_set(self):
        skills = load_skills(SKILLS_DIR)
        for skill in skills:
            assert skill.path.endswith("SKILL.md")
            assert Path(skill.path).is_file()


class TestFormatForPrompt:
    def test_format_returns_xml(self):
        skills = load_skills(SKILLS_DIR)
        xml = format_for_prompt(skills)
        assert xml.startswith("<available_skills>")
        assert xml.endswith("</available_skills>")

    def test_format_contains_all_skills(self):
        skills = load_skills(SKILLS_DIR)
        xml = format_for_prompt(skills)
        assert 'name="list_folder"' in xml
        assert 'name="read_excel"' in xml
        assert 'name="search_files"' in xml

    def test_format_contains_descriptions(self):
        skills = load_skills(SKILLS_DIR)
        xml = format_for_prompt(skills)
        assert "List all files" in xml
        assert "Read an Excel file" in xml
        assert "Search for a keyword" in xml

    def test_format_empty_list(self):
        xml = format_for_prompt([])
        assert xml == "<available_skills>\n</available_skills>"


class TestMalformedSkills:
    def test_nonexistent_directory(self):
        skills = load_skills(Path("/nonexistent/path"))
        assert skills == []

    def test_no_frontmatter(self, tmp_path):
        skill_dir = tmp_path / "bad_skill"
        skill_dir.mkdir()
        (skill_dir / "SKILL.md").write_text("# No frontmatter here\nJust text.")
        skills = load_skills(tmp_path)
        assert skills == []

    def test_missing_name(self, tmp_path):
        skill_dir = tmp_path / "bad_skill"
        skill_dir.mkdir()
        (skill_dir / "SKILL.md").write_text(
            "---\ndescription: Something\n---\n\nBody"
        )
        skills = load_skills(tmp_path)
        assert skills == []

    def test_missing_description(self, tmp_path):
        skill_dir = tmp_path / "bad_skill"
        skill_dir.mkdir()
        (skill_dir / "SKILL.md").write_text("---\nname: test\n---\n\nBody")
        skills = load_skills(tmp_path)
        assert skills == []

    def test_invalid_yaml(self, tmp_path):
        skill_dir = tmp_path / "bad_skill"
        skill_dir.mkdir()
        (skill_dir / "SKILL.md").write_text("---\n: [invalid yaml\n---\n\nBody")
        skills = load_skills(tmp_path)
        assert skills == []

    def test_valid_skill_alongside_malformed(self, tmp_path):
        # One good, one bad — only good one should load
        good_dir = tmp_path / "good"
        good_dir.mkdir()
        (good_dir / "SKILL.md").write_text(
            "---\nname: good\ndescription: A good skill\n---\n\n# Instructions\nDo stuff."
        )
        bad_dir = tmp_path / "bad"
        bad_dir.mkdir()
        (bad_dir / "SKILL.md").write_text("no frontmatter")
        skills = load_skills(tmp_path)
        assert len(skills) == 1
        assert skills[0].name == "good"
