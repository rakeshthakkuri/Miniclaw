"""read_excel tool implementation."""

from __future__ import annotations

import zipfile
from pathlib import Path
from typing import Any, TYPE_CHECKING

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

if TYPE_CHECKING:
    from miniclaw.path_validator import PathValidator


def read_excel(
    file_path: str,
    max_rows: int = 50,
    path_validator: "PathValidator | None" = None,
) -> dict:
    """Read an Excel file using openpyxl.

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If the file is not a valid Excel file.
        PathViolationError: If the file is outside the sandbox.
    """
    if path_validator:
        safe_path = path_validator.validate_str(file_path)
    else:
        safe_path = file_path

    p = Path(safe_path)
    if not p.exists():
        raise FileNotFoundError(f"File not found: {file_path}")
    if not p.is_file():
        raise ValueError(f"Not a file: {file_path}")

    try:
        wb = load_workbook(p, read_only=True, data_only=True)
    except (InvalidFileException, KeyError, zipfile.BadZipFile) as e:
        raise ValueError(f"Cannot read '{p.name}' — not a valid Excel file: {e}") from e

    ws = wb.active

    all_rows: list[list[Any]] = []
    headers: list[str] = []
    for i, row in enumerate(ws.iter_rows(values_only=True)):
        if i == 0:
            headers = [str(cell) if cell is not None else "" for cell in row]
            continue
        if i > max_rows:
            break
        all_rows.append([_serialize_cell(cell) for cell in row])

    total_rows = ws.max_row - 1 if ws.max_row else 0
    total_columns = ws.max_column or 0

    wb.close()

    return {
        "file": str(p),
        "sheet_name": ws.title,
        "headers": headers,
        "rows": all_rows,
        "total_rows": total_rows,
        "total_columns": total_columns,
    }


def _serialize_cell(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (int, float, bool)):
        return value
    return str(value)
