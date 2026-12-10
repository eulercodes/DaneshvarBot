import pytest

from bot import schema as S
from bot.sheets import (
    RowMovedError,
    SheetFullError,
    Tracker,
    TrackerError,
    extract_sheet_id,
    safe_cell,
    validate_backend,
)

from .conftest import FakeBackend


def add(tracker, today, name="Dr. Ada Lovelace", uni="Uni X", **extra):
    fields = {S.COL_NAME: name, S.COL_UNIVERSITY: uni, **extra}
    return tracker.add("M", fields, today)


def test_extract_sheet_id():
    sid = "1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789abcdefg"
    assert extract_sheet_id(f"https://docs.google.com/spreadsheets/d/{sid}/edit#gid=0") == sid
    assert extract_sheet_id(sid) == sid
    assert extract_sheet_id("hello") is None
    assert extract_sheet_id("") is None


@pytest.mark.parametrize("raw", ["=IMPORTXML(1)", "+1", "-2", "@x"])
def test_safe_cell_blocks_formulas(raw):
    assert safe_cell(raw).startswith("'")


def test_safe_cell_keeps_normal_text():
    assert safe_cell("  Dr. Ada  ") == "Dr. Ada"


def test_add_fills_first_empty_row(tracker, today):
    p1 = add(tracker, today)
    p2 = add(tracker, today, name="Prof Two")
    assert (p1.row, p2.row) == (3, 4)
    names = [p.name for p in tracker.professors()]
    assert names == ["Dr. Ada Lovelace", "Prof Two"]


def test_add_writes_only_known_columns_and_audit_fields(tracker, backend, today):
    add(tracker, today, **{"Column That Does Not Exist": "x"})
    _, cells = backend.writes[-1]
    headers = backend.sheets[S.MASTERS][1]
    written = {headers[c - 1] for _, c, _ in cells}
    assert "Column That Does Not Exist" not in written
    assert {S.COL_CREATED, S.COL_UPDATED, S.COL_SOURCE} <= written


def test_add_never_touches_formula_columns(tracker, backend, today):
    add(tracker, today)
    headers = backend.sheets[S.MASTERS][1]
    _, cells = backend.writes[-1]
    written = {headers[c - 1] for _, c, _ in cells}
    assert not written & {
        S.COL_OVERALL,
        S.COL_RANK,
        S.COL_AUTO_PRIORITY,
        "Deadline Status",
        "Duplicate Check",
    }


def test_add_skips_rows_that_already_have_data(today):
    backend = FakeBackend(free_rows=3)
    backend.set_named(S.MASTERS, 3, {S.COL_NAME: "Existing", S.COL_UNIVERSITY: "U"})
    tracker = Tracker(backend, ttl=0)
    assert add(tracker, today).row == 4


def test_sheet_full(today):
    backend = FakeBackend(free_rows=1)
    tracker = Tracker(backend, ttl=0)
    add(tracker, today)
    with pytest.raises(SheetFullError):
        add(tracker, today, name="Another")


def test_update_writes_changes_and_last_updated(tracker, backend, today):
    p = add(tracker, today)
    tracker.update(p, {S.COL_PRIORITY: "High"}, today)
    row = dict(zip(backend.sheets[S.MASTERS][1], backend.sheets[S.MASTERS][p.row - 1], strict=False))
    assert row[S.COL_PRIORITY] == "High"
    assert row[S.COL_UPDATED] == "2026-12-09"


def test_get_detects_moved_row(tracker, backend, today):
    p = add(tracker, today)
    backend.set_named(S.MASTERS, p.row, {S.COL_NAME: "Someone Else"})
    with pytest.raises(RowMovedError):
        tracker.get("M", p.row, p.key)


def test_get_missing_row(tracker):
    with pytest.raises(RowMovedError):
        tracker.get("M", 200, "abcdef")


def test_validate_rejects_sheet_without_tabs():
    class Empty:
        def titles(self):
            return ["Sheet1"]

        def read(self, t):
            return []

    with pytest.raises(TrackerError, match="Master"):
        validate_backend(Empty())


def test_validate_reports_missing_columns():
    class Partial:
        def titles(self):
            return [S.MASTERS]

        def read(self, t):
            return [[], ["Professor Name", "University"]]

    with pytest.raises(TrackerError, match="missing columns"):
        validate_backend(Partial())


def test_columns_can_be_reordered(today):
    """The bot finds columns by name, so a reordered sheet still works."""
    backend = FakeBackend()
    grid = backend.sheets[S.MASTERS]
    for row in grid:
        row.reverse()
    tracker = Tracker(backend, ttl=0)
    p = tracker.add("M", {S.COL_NAME: "Rev Prof", S.COL_UNIVERSITY: "U"}, today)
    assert tracker.get("M", p.row).name == "Rev Prof"


def test_cache_respects_ttl(backend, today):
    t = {"now": 0.0}
    tracker = Tracker(backend, ttl=30, clock=lambda: t["now"])
    tracker.professors()
    backend.set_named(S.MASTERS, 3, {S.COL_NAME: "Late", S.COL_UNIVERSITY: "U"})
    assert tracker.professors() == []  # cached
    t["now"] = 31
    assert [p.name for p in tracker.professors()] == ["Late"]
