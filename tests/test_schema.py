"""The bot must agree with the workbook template, which defines the import/export format."""

from pathlib import Path

import openpyxl

from bot import colmap, transfer
from bot import schema as S

TEMPLATE = Path(__file__).resolve().parent.parent / "template" / "Daneshvar.xlsx"


def headers(sheet: str) -> list[str]:
    ws = openpyxl.load_workbook(TEMPLATE, read_only=True)[sheet]
    return [c.value or "" for c in next(ws.iter_rows(min_row=2, max_row=2))]


def test_every_private_and_exported_column_exists_in_the_template():
    template = set(headers(S.MASTERS)) | set(headers(S.DOCTORATE))
    missing = [c for c in [*colmap.PRIVATE, *colmap.PUBLIC, *transfer.EXPORT_COLUMNS] if c not in template]
    assert not missing, f"not in template: {missing}"


def test_doctorate_template_has_funding_columns():
    assert {S.COL_FUNDING, S.COL_FULLY_FUNDED} <= set(headers(S.DOCTORATE))


def test_required_import_columns():
    assert S.REQUIRED_COLUMNS == [S.COL_NAME, S.COL_UNIVERSITY]
