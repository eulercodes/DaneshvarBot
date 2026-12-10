"""Google Sheets access and the Tracker service the handlers use.

Design notes (kept deliberately small so the bot fits in ~100 MB of RAM):

* One batched read per worksheet, cached for a few seconds per user.
* Writes are a single ``values:batchUpdate`` call per action.
* Columns are located by header name, so the sheet may be reordered freely.
* Formula columns are never written. Only input cells are touched.
"""

from __future__ import annotations

import re
import time
from collections import OrderedDict
from dataclasses import dataclass
from datetime import date
from typing import Protocol

from . import schema as S
from .models import Professor, fmt_date

HEADER_SCAN_ROWS = 6
_SHEET_ID_RE = re.compile(r"/spreadsheets/d/([a-zA-Z0-9_-]{20,})")
_BARE_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{30,}$")


class TrackerError(Exception):
    """An error with a message that is safe to show to the user."""


class SheetFullError(TrackerError):
    pass


class RowMovedError(TrackerError):
    pass


def safe_cell(text: str) -> str:
    """Neutralise spreadsheet formula injection in user-typed text.

    Values are written with USER_ENTERED so dates parse, which means a message like
    ``=IMPORTXML(...)`` would otherwise become a live formula in the user's sheet.
    """
    text = (text or "").strip()
    if text and text[0] in "=+-@":
        return "'" + text
    return text


def extract_sheet_id(text: str) -> str | None:
    text = (text or "").strip()
    m = _SHEET_ID_RE.search(text)
    if m:
        return m.group(1)
    if _BARE_ID_RE.match(text):
        return text
    return None


class SheetBackend(Protocol):
    def titles(self) -> list[str]: ...

    def read(self, title: str) -> list[list[str]]: ...

    def write(self, title: str, cells: list[tuple[int, int, str]]) -> None:
        """Write ``(row, col, value)`` cells (1-based) as user-entered values."""


class GspreadBackend:
    """Real backend using gspread and a service account."""

    def __init__(self, spreadsheet):
        self._ss = spreadsheet
        self._ws: dict[str, object] = {}

    def _worksheet(self, title: str):
        if title not in self._ws:
            self._ws[title] = self._ss.worksheet(title)
        return self._ws[title]

    def titles(self) -> list[str]:
        return [w.title for w in self._ss.worksheets()]

    def read(self, title: str) -> list[list[str]]:
        return self._worksheet(title).get_all_values()

    def write(self, title: str, cells: list[tuple[int, int, str]]) -> None:
        from gspread.utils import rowcol_to_a1

        if not cells:
            return
        data = [{"range": rowcol_to_a1(r, c), "values": [[v]]} for r, c, v in cells]
        self._worksheet(title).batch_update(data, value_input_option="USER_ENTERED")


@dataclass
class Table:
    title: str
    track: str
    header_row: int  # 1-based
    columns: dict[str, int]  # header -> 1-based column
    rows: list[list[str]]  # rows below the header (index 0 is header_row + 1)

    def missing(self, required: list[str]) -> list[str]:
        return [c for c in required if c not in self.columns]


def parse_table(title: str, values: list[list[str]]) -> Table | None:
    """Locate the header row and index the columns. Returns None if there is none."""
    for i, row in enumerate(values[:HEADER_SCAN_ROWS]):
        cleaned = [c.strip() for c in row]
        if S.COL_NAME in cleaned:
            columns: dict[str, int] = {}
            for j, name in enumerate(cleaned, start=1):
                if name and name not in columns:
                    columns[name] = j
            return Table(
                title=title,
                track=S.TRACK_BY_TITLE.get(title, "M"),
                header_row=i + 1,
                columns=columns,
                rows=values[i + 1 :],
            )
    return None


def validate_backend(backend: SheetBackend) -> dict[str, Table]:
    """Check a freshly connected spreadsheet. Raises TrackerError with a helpful message."""
    titles = backend.titles()
    found = [t for t in S.TRACKS.values() if t in titles]
    if not found:
        raise TrackerError(
            'I can open that sheet, but it has no "Master\'s" or "Doctorate\'s" tab. '
            "Use the Daneshvar template (see /connect)."
        )
    tables: dict[str, Table] = {}
    for title in found:
        table = parse_table(title, backend.read(title))
        if table is None:
            raise TrackerError(f'The "{title}" tab has no "Professor Name" header row.')
        missing = table.missing(S.REQUIRED_COLUMNS)
        if missing:
            raise TrackerError(
                f'The "{title}" tab is missing columns: '
                + ", ".join(missing[:8])
                + (" ..." if len(missing) > 8 else "")
            )
        tables[title] = table
    return tables


class Tracker:
    """Reads professors and applies changes for one user's spreadsheet."""

    def __init__(self, backend: SheetBackend, ttl: float = 30.0, clock=time.monotonic):
        self._backend = backend
        self._ttl = ttl
        self._clock = clock
        self._tables: dict[str, Table] | None = None
        self._loaded_at = 0.0

    # ---- reading ----
    def invalidate(self) -> None:
        self._tables = None

    def tables(self, fresh: bool = False) -> dict[str, Table]:
        now = self._clock()
        if fresh or self._tables is None or now - self._loaded_at > self._ttl:
            self._tables = validate_backend(self._backend)
            self._loaded_at = now
        return self._tables

    def professors(self, track: str | None = None, fresh: bool = False) -> list[Professor]:
        out: list[Professor] = []
        for title, table in self.tables(fresh).items():
            t = S.TRACK_BY_TITLE[title]
            if track and t != track:
                continue
            out.extend(_professors_from_table(table, t))
        return out

    def get(self, track: str, row: int, key: str | None = None, fresh: bool = True) -> Professor:
        """Fetch one professor. When ``key`` is given the row must still match it."""
        for prof in self.professors(track, fresh=fresh):
            if prof.row == row:
                if key is not None and prof.key != key:
                    raise RowMovedError(
                        "That row changed since the message was sent (maybe you sorted the "
                        "sheet). Open the professor again with /find or /list."
                    )
                return prof
        raise RowMovedError("I could not find that professor any more. Try /find or /list.")

    # ---- writing ----
    def update(self, prof: Professor, changes: dict[str, str], today: date) -> list[str]:
        """Write ``changes`` to the professor's row. Returns the columns actually written."""
        table = self.tables()[S.TRACKS[prof.track]]
        changes = dict(changes)
        changes[S.COL_UPDATED] = fmt_date(today)
        cells = []
        written = []
        for col, value in changes.items():
            idx = table.columns.get(col)
            if idx is None:
                continue
            cells.append((prof.row, idx, value))
            written.append(col)
        self._backend.write(table.title, cells)
        self.invalidate()
        return written

    def add(self, track: str, fields: dict[str, str], today: date) -> Professor:
        """Fill the first empty pre-built row on the track's tab."""
        title = S.TRACKS[track]
        table = self.tables(fresh=True).get(title)
        if table is None:
            raise TrackerError(f'Your sheet has no "{title}" tab.')
        name_idx = table.columns[S.COL_NAME] - 1
        uni_idx = table.columns.get(S.COL_UNIVERSITY, 0) - 1
        target = None
        for offset, row in enumerate(table.rows):
            name = row[name_idx].strip() if name_idx < len(row) else ""
            uni = row[uni_idx].strip() if 0 <= uni_idx < len(row) else ""
            if not name and not uni:
                target = table.header_row + 1 + offset
                break
        if target is None:
            raise SheetFullError(
                f'The "{title}" tab has no empty rows left. Insert rows above the last row '
                "and drag the formulas down (see docs/SHEET_SCHEMA.md), then try again."
            )
        values = dict(fields)
        values.setdefault(S.COL_CREATED, fmt_date(today))
        values.setdefault(S.COL_UPDATED, fmt_date(today))
        values.setdefault(S.COL_SOURCE, "Telegram bot")
        cells = [
            (target, table.columns[col], val)
            for col, val in values.items()
            if col in table.columns and val != ""
        ]
        self._backend.write(title, cells)
        self.invalidate()
        return Professor(track, target, {k: v for k, v in values.items()})


def _professors_from_table(table: Table, track: str) -> list[Professor]:
    name_idx = table.columns[S.COL_NAME] - 1
    out: list[Professor] = []
    for offset, row in enumerate(table.rows):
        if name_idx >= len(row) or not row[name_idx].strip():
            continue
        data = {}
        for col, idx in table.columns.items():
            data[col] = row[idx - 1].strip() if idx - 1 < len(row) else ""
        out.append(Professor(track, table.header_row + 1 + offset, data))
    return out


class TrackerCache:
    """Bounded LRU of per-user Trackers so memory stays flat with many users."""

    def __init__(self, factory, max_size: int = 64):
        self._factory = factory
        self._max = max_size
        self._items: OrderedDict[tuple[int, str], Tracker] = OrderedDict()

    def get(self, user_id: int, sheet_id: str) -> Tracker:
        key = (user_id, sheet_id)
        if key in self._items:
            self._items.move_to_end(key)
            return self._items[key]
        tracker = self._factory(sheet_id)
        self._items[key] = tracker
        while len(self._items) > self._max:
            self._items.popitem(last=False)
        return tracker

    def drop(self, user_id: int) -> None:
        for key in [k for k in self._items if k[0] == user_id]:
            del self._items[key]
