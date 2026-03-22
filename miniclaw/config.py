"""Configuration loader for MiniClaw.

Loads .env for API keys, parses workspace markdown files, and exposes a Config
dataclass. The LLM_PROVIDER flag controls the LLM backend, ALLOWED_FOLDER
controls the filesystem sandbox, and TELEGRAM_* settings enable the bot.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from dotenv import load_dotenv


@dataclass
class SoulConfig:
    """Parsed SOUL.md: frontmatter metadata + body content."""

    name: str
    emoji: str
    content: str


@dataclass
class Config:
    """Top-level configuration for MiniClaw."""

    llm_provider: str
    api_key: str
    model: str
    soul: SoulConfig
    user_context: str
    memory: str
    project_root: Path
    workspace_dir: Path
    skills_dir: Path
    session_store_dir: Path
    allowed_folder: str
    telegram_bot_token: str | None = None
    telegram_allowed_users: list[int] = field(default_factory=list)


def _parse_frontmatter(text: str) -> tuple[dict, str]:
    """Split a markdown file into YAML frontmatter dict and body string."""
    stripped = text.strip()
    if not stripped.startswith("---"):
        return {}, text

    end = stripped.find("---", 3)
    if end == -1:
        return {}, text

    yaml_str = stripped[3:end]
    body = stripped[end + 3 :].strip()
    meta = yaml.safe_load(yaml_str) or {}
    return meta, body


def _read_file(path: Path) -> str:
    """Read a file and return its contents, or empty string if missing."""
    if path.is_file():
        return path.read_text(encoding="utf-8")
    return ""


def load_config(project_root: Path | str | None = None) -> Config:
    """Load full MiniClaw configuration.

    Raises:
        ValueError: On unknown provider, missing API key, or bad allowed folder.
    """
    if project_root is None:
        project_root = Path(__file__).resolve().parent.parent
    project_root = Path(project_root)

    env_path = project_root / ".env"
    load_dotenv(env_path)

    # ── LLM provider ──────────────────────────────────────────────
    provider = os.environ.get("LLM_PROVIDER", "gemini").lower().strip()

    if provider == "claude":
        api_key = os.environ.get("ANTHROPIC_API_KEY", "")
        if not api_key:
            raise ValueError(
                "LLM_PROVIDER=claude but ANTHROPIC_API_KEY is not set. "
                "Add it to your .env file or export it."
            )
        model = os.environ.get("LLM_MODEL", "claude-sonnet-4-20250514")
    elif provider == "gemini":
        api_key = os.environ.get("GEMINI_API_KEY", "")
        if not api_key:
            raise ValueError(
                "LLM_PROVIDER=gemini but GEMINI_API_KEY is not set. "
                "Add it to your .env file or export it."
            )
        model = os.environ.get("LLM_MODEL", "gemini-2.5-flash")
    else:
        raise ValueError(
            f"Unknown LLM_PROVIDER='{provider}'. Use 'claude' or 'gemini'."
        )

    # ── Folder sandbox ────────────────────────────────────────────
    raw_folder = os.environ.get("ALLOWED_FOLDER", "")
    if raw_folder:
        allowed_folder = str(Path(raw_folder).expanduser().resolve())
        if not Path(allowed_folder).is_dir():
            raise ValueError(
                f"ALLOWED_FOLDER '{allowed_folder}' does not exist or is not a directory."
            )
    else:
        allowed_folder = str(Path.cwd())

    # ── Telegram (optional) ───────────────────────────────────────
    telegram_bot_token = os.environ.get("TELEGRAM_BOT_TOKEN") or None
    telegram_allowed_users_raw = os.environ.get("TELEGRAM_ALLOWED_USERS", "")
    telegram_allowed_users = [
        int(uid.strip())
        for uid in telegram_allowed_users_raw.split(",")
        if uid.strip().isdigit()
    ]

    # ── Workspace files ───────────────────────────────────────────
    workspace_dir = project_root / "workspace"
    skills_dir = project_root / "skills"
    session_store_dir = project_root / "session_store"

    soul_raw = _read_file(workspace_dir / "SOUL.md")
    soul_meta, soul_body = _parse_frontmatter(soul_raw)
    soul = SoulConfig(
        name=soul_meta.get("name", "MiniClaw"),
        emoji=soul_meta.get("emoji", "🦞"),
        content=soul_body,
    )

    user_context = _read_file(workspace_dir / "USER.md")
    memory = _read_file(workspace_dir / "MEMORY.md")

    return Config(
        llm_provider=provider,
        api_key=api_key,
        model=model,
        soul=soul,
        user_context=user_context,
        memory=memory,
        project_root=project_root,
        workspace_dir=workspace_dir,
        skills_dir=skills_dir,
        session_store_dir=session_store_dir,
        allowed_folder=allowed_folder,
        telegram_bot_token=telegram_bot_token,
        telegram_allowed_users=telegram_allowed_users,
    )
