"""list_folder tool implementation."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from miniclaw.path_validator import PathValidator


def list_folder(
    folder_path: str,
    path_validator: "PathValidator | None" = None,
) -> dict:
    """List files in a directory.

    Returns:
        Dict with folder path, file list (name, size, type), and counts.

    Raises:
        FileNotFoundError: If the folder does not exist.
        PathViolationError: If the folder is outside the sandbox.
    """
    if path_validator:
        safe_path = path_validator.validate_str(folder_path)
    else:
        safe_path = folder_path

    p = Path(safe_path)
    if not p.exists():
        raise FileNotFoundError(f"Folder not found: {folder_path}")
    if not p.is_dir():
        raise NotADirectoryError(f"Not a directory: {folder_path}")

    files = []
    excel_count = 0
    for entry in sorted(p.iterdir()):
        if not entry.is_file():
            continue
        ext = entry.suffix.lower()
        file_type = _extension_to_type(ext)
        size = entry.stat().st_size
        files.append({
            "name": entry.name,
            "size_bytes": size,
            "type": file_type,
        })
        if ext in (".xlsx", ".xls"):
            excel_count += 1

    return {
        "folder": str(p),
        "files": files,
        "total_count": len(files),
        "excel_count": excel_count,
    }


def _extension_to_type(ext: str) -> str:
    """Map a file extension to a human-readable type string."""
    mapping = {
        ".xlsx": "xlsx", ".xls": "xls", ".csv": "csv", ".txt": "txt",
        ".json": "json", ".md": "md", ".pdf": "pdf", ".py": "py",
    }
    return mapping.get(ext, ext.lstrip(".") if ext else "unknown")
