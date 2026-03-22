"""Discovers and parses SKILL.md files from the skills/ directory.

Each skill folder contains a SKILL.md with YAML frontmatter (name, description,
parameters) and a Markdown body (instructions for the LLM). This module walks the
skills directory, parses each file, and returns structured Skill objects.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from xml.sax.saxutils import escape

import yaml

logger = logging.getLogger(__name__)


@dataclass
class SkillParameter:
    """A single parameter definition for a skill."""

    name: str
    type: str
    description: str
    required: bool = True


@dataclass
class Skill:
    """A parsed skill definition from a SKILL.md file."""

    name: str
    description: str
    parameters: list[SkillParameter]
    instructions: str
    path: str


def _parse_skill_md(path: Path) -> Skill | None:
    """Parse a single SKILL.md file into a Skill object.

    Returns None if the file is malformed or missing required fields.
    """
    try:
        text = path.read_text(encoding="utf-8").strip()
    except OSError as e:
        logger.warning("Could not read %s: %s", path, e)
        return None

    # Split frontmatter
    if not text.startswith("---"):
        logger.warning("No YAML frontmatter in %s", path)
        return None

    end = text.find("---", 3)
    if end == -1:
        logger.warning("Unclosed YAML frontmatter in %s", path)
        return None

    yaml_str = text[3:end]
    body = text[end + 3 :].strip()

    try:
        meta = yaml.safe_load(yaml_str)
    except yaml.YAMLError as e:
        logger.warning("Invalid YAML in %s: %s", path, e)
        return None

    if not isinstance(meta, dict):
        logger.warning("Frontmatter is not a mapping in %s", path)
        return None

    name = meta.get("name")
    description = meta.get("description")
    if not name or not description:
        logger.warning("Missing name or description in %s", path)
        return None

    # Parse parameters
    raw_params = meta.get("parameters", [])
    parameters: list[SkillParameter] = []
    for p in raw_params:
        if not isinstance(p, dict) or "name" not in p:
            logger.warning("Skipping malformed parameter in %s", path)
            continue
        parameters.append(
            SkillParameter(
                name=p["name"],
                type=p.get("type", "string"),
                description=p.get("description", ""),
                required=p.get("required", True),
            )
        )

    return Skill(
        name=name,
        description=description,
        parameters=parameters,
        instructions=body,
        path=str(path),
    )


def load_skills(skills_dir: Path | str) -> list[Skill]:
    """Discover and parse all SKILL.md files under the given directory.

    Walks each immediate subdirectory of *skills_dir* looking for a ``SKILL.md``
    file. Malformed or unreadable skills are logged and skipped.

    Returns:
        A sorted list of :class:`Skill` objects (sorted by name).
    """
    skills_dir = Path(skills_dir)
    if not skills_dir.is_dir():
        logger.warning("Skills directory does not exist: %s", skills_dir)
        return []

    skills: list[Skill] = []
    for child in sorted(skills_dir.iterdir()):
        if not child.is_dir():
            continue
        skill_md = child / "SKILL.md"
        if not skill_md.is_file():
            continue
        skill = _parse_skill_md(skill_md)
        if skill is not None:
            skills.append(skill)

    return skills


def format_for_prompt(skills: list[Skill]) -> str:
    """Format skills as an XML-style block for injection into the system prompt.

    Returns a string like::

        <available_skills>
          <skill name="list_folder" description="List all files..."/>
          ...
        </available_skills>
    """
    lines = ["<available_skills>"]
    for skill in skills:
        lines.append(
            f'  <skill name="{escape(skill.name)}" '
            f'description="{escape(skill.description)}"/>'
        )
    lines.append("</available_skills>")
    return "\n".join(lines)
