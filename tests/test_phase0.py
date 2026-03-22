"""Phase 0 tests: scaffolding, directories, xlsx files, imports."""

import os
import pytest
from openpyxl import load_workbook

BASE = os.path.join(os.path.dirname(__file__), "..")


class TestDirectoryStructure:
    def test_workspace_dir_exists(self):
        assert os.path.isdir(os.path.join(BASE, "workspace"))

    def test_skills_dirs_exist(self):
        for skill in ("list_folder", "read_excel", "search_files"):
            assert os.path.isdir(os.path.join(BASE, "skills", skill))

    def test_miniclaw_package_exists(self):
        assert os.path.isdir(os.path.join(BASE, "miniclaw"))
        assert os.path.isdir(os.path.join(BASE, "miniclaw", "tools"))

    def test_session_store_exists(self):
        assert os.path.isdir(os.path.join(BASE, "session_store"))

    def test_test_data_exists(self):
        assert os.path.isdir(os.path.join(BASE, "test_data"))


class TestExcelFiles:
    EXPECTED_FILES = [
        "sales_q1.xlsx",
        "inventory.xlsx",
        "employee_list.xlsx",
        "budget_2025.xlsx",
        "project_tracker.xlsx",
    ]

    def test_all_xlsx_files_exist(self):
        for fname in self.EXPECTED_FILES:
            path = os.path.join(BASE, "test_data", fname)
            assert os.path.isfile(path), f"Missing: {fname}"

    @pytest.mark.parametrize("filename", EXPECTED_FILES)
    def test_xlsx_readable_with_openpyxl(self, filename):
        path = os.path.join(BASE, "test_data", filename)
        wb = load_workbook(path)
        ws = wb.active
        assert ws.max_row > 1, f"{filename} has no data rows"
        wb.close()

    def test_sales_q1_row_count(self):
        wb = load_workbook(os.path.join(BASE, "test_data", "sales_q1.xlsx"))
        ws = wb.active
        assert ws.max_row == 21  # 1 header + 20 data
        wb.close()

    def test_inventory_row_count(self):
        wb = load_workbook(os.path.join(BASE, "test_data", "inventory.xlsx"))
        ws = wb.active
        assert ws.max_row == 16  # 1 header + 15 data
        wb.close()


class TestImports:
    def test_import_miniclaw(self):
        import miniclaw

    def test_import_config(self):
        from miniclaw import config
