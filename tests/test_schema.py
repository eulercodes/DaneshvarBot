"""The bot must agree with the real workbook template, column for column."""

from bot import schema as S
from bot.sheets import parse_table

from .conftest import FakeBackend, template_headers


def test_required_columns_exist_in_template():
    for title in S.TRACKS.values():
        headers = set(template_headers(title))
        missing = [c for c in S.REQUIRED_COLUMNS if c not in headers]
        assert not missing, f"{title} template lacks {missing}"


def test_every_schema_constant_exists_in_masters_template():
    headers = set(template_headers(S.MASTERS))
    consts = {v for k, v in vars(S).items() if k.startswith("COL_") and isinstance(v, str)}
    doctorate_only = {S.COL_FUNDING, S.COL_FULLY_FUNDED}
    assert consts - doctorate_only <= headers


def test_doctorate_has_funding_columns():
    headers = set(template_headers(S.DOCTORATE))
    assert {S.COL_FUNDING, S.COL_FULLY_FUNDED} <= headers


def test_header_row_detected_on_row_two():
    table = parse_table(S.MASTERS, FakeBackend().read(S.MASTERS))
    assert table.header_row == 2
    assert table.columns[S.COL_NAME] >= 1
