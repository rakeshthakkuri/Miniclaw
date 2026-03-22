"""search_files tool implementation."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, TYPE_CHECKING

from openpyxl import load_workbook

if TYPE_CHECKING:
    from miniclaw.path_validator import PathValidator


def search_files(
    folder_path: str,
    query: str,
    file_types: str = "xlsx,csv,txt",
    path_validator: "PathValidator | None" = None,
) -> dict:
    """Search across files in a directory for a keyword/pattern.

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

    extensions = {f".{ext.strip().lower()}" for ext in file_types.split(",")}
    query_lower = query.lower()

    matches: list[dict] = []
    files_searched = 0

    for entry in sorted(p.iterdir()):
        if not entry.is_file():
            continue
        if entry.suffix.lower() not in extensions:
            continue

        files_searched += 1
        file_matches: list[dict] = []

        if entry.suffix.lower() in (".xlsx", ".xls"):
            file_matches = _search_excel(entry, query_lower)
        elif entry.suffix.lower() == ".csv":
            file_matches = _search_csv(entry, query_lower)
        elif entry.suffix.lower() == ".txt":
            file_matches = _search_text(entry, query_lower)

        if file_matches:
            matches.append({"file": entry.name, "matches": file_matches})

    total_matches = sum(len(m["matches"]) for m in matches)

    return {
        "folder": str(p),
        "query": query,
        "matches": matches,
        "total_matches": total_matches,
        "files_searched": files_searched,
    }


def _search_excel(path: Path, query_lower: str) -> list[dict]:
    results: list[dict] = []
    try:
        wb = load_workbook(path, read_only=True, data_only=True)
    except Exception:
        return results
    ws = wb.active

    headers: list[str] = []
    for i, row in enumerate(ws.iter_rows(values_only=True)):
        if i == 0:
            headers = [str(c) if c is not None else "" for c in row]
            for j, cell in enumerate(row):
                if cell is not None and query_lower in str(cell).lower():
                    results.append({
                        "row": 1,
                        "column": headers[j] if j < len(headers) else f"col_{j}",
                        "value": str(cell),
                    })
            continue
        for j, cell in enumerate(row):
            if cell is not None and query_lower in str(cell).lower():
                col_name = headers[j] if j < len(headers) else f"col_{j}"
                results.append({"row": i + 1, "column": col_name, "value": str(cell)})

    wb.close()
    return results


def _search_csv(path: Path, query_lower: str) -> list[dict]:
    results: list[dict] = []
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        headers: list[str] = []
        for i, row in enumerate(reader):
            if i == 0:
                headers = row
            for j, cell in enumerate(row):
                if query_lower in cell.lower():
                    col_name = headers[j] if j < len(headers) else f"col_{j}"
                    results.append({"row": i + 1, "column": col_name, "value": cell})
    return results


def _search_text(path: Path, query_lower: str) -> list[dict]:
    results: list[dict] = []
    with open(path, encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            if query_lower in line.lower():
                results.append({"row": i, "column": "line", "value": line.rstrip("\n")})
    return results
