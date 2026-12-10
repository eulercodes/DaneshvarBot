"""Test fixtures: a fake sheet backend built from the real template's headers."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import openpyxl
import pytest

from bot import schema as S
from bot.sheets import Tracker

TEMPLATE = Path(__file__).resolve().parent.parent / "template" / "Daneshvar.xlsx"
TODAY = date(2026, 12, 9)


def template_headers(sheet: str) -> list[str]:
    wb = openpyxl.load_workbook(TEMPLATE, read_only=True)
    ws = wb[sheet]
    return [c.value or "" for c in next(ws.iter_rows(min_row=2, max_row=2))]


class FakeBackend:
    """In-memory stand-in for a Google spreadsheet (rows 1-2 are band + header)."""

    def __init__(self, free_rows: int = 5):
        self.sheets: dict[str, list[list[str]]] = {}
        for title in S.TRACKS.values():
            headers = template_headers(title)
            grid = [[""] * len(headers), list(headers)]
            grid += [[""] * len(headers) for _ in range(free_rows)]
            self.sheets[title] = grid
        self.writes: list[tuple[str, list]] = []

    def titles(self):
        return list(self.sheets)

    def read(self, title):
        return [list(r) for r in self.sheets[title]]

    def write(self, title, cells):
        self.writes.append((title, list(cells)))
        grid = self.sheets[title]
        for r, c, v in cells:
            grid[r - 1][c - 1] = v

    # helpers for tests
    def put(self, title, row, **values):
        headers = self.sheets[title][1]
        for col, val in values.items():
            self.sheets[title][row - 1][headers.index(col.replace("_", " "))] = val

    def set_named(self, title, row, mapping):
        headers = self.sheets[title][1]
        for col, val in mapping.items():
            self.sheets[title][row - 1][headers.index(col)] = val


@pytest.fixture
def backend():
    return FakeBackend()


@pytest.fixture
def tracker(backend):
    return Tracker(backend, ttl=0)  # ttl=0: always re-read


@pytest.fixture
def today():
    return TODAY
