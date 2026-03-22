"""Path sandbox validator.

Ensures all file operations stay within the configured ALLOWED_FOLDER.
Enforced at the tool level, not the prompt level — the LLM cannot bypass it.
"""

from __future__ import annotations

from pathlib import Path


class PathViolationError(Exception):
    """Raised when a path escapes the allowed folder."""


class PathValidator:
    """Validates that requested paths stay within an allowed folder.

    Resolution rules:
        1. Expand ``~`` to the home directory.
        2. If relative, resolve against the allowed folder.
        3. Resolve symlinks via ``Path.resolve()``.
        4. Check that the resolved path starts with the allowed folder.
    """

    def __init__(self, allowed_folder: str) -> None:
        self.allowed_folder = Path(allowed_folder).resolve()

    def validate(self, requested_path: str) -> Path:
        """Validate and resolve a path. Returns the safe absolute path.

        Raises:
            PathViolationError: If the resolved path is outside the sandbox.
        """
        raw = Path(requested_path).expanduser()

        if not raw.is_absolute():
            resolved = (self.allowed_folder / raw).resolve()
        else:
            resolved = raw.resolve()

        if not (resolved == self.allowed_folder or str(resolved).startswith(str(self.allowed_folder) + "/")):
            raise PathViolationError(
                f"Access denied: '{requested_path}' is outside the allowed "
                f"folder '{self.allowed_folder}'. "
                f"The agent can only access files in: {self.allowed_folder}"
            )

        return resolved

    def validate_str(self, requested_path: str) -> str:
        """Convenience: returns the validated path as a string."""
        return str(self.validate(requested_path))
