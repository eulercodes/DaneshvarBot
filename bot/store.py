"""Tiny SQLite store: which Google Sheet belongs to which Telegram user.

Only the Telegram user id, chat id, sheet id and notification settings are kept.
No professor data, email addresses or sheet contents are ever stored by the bot.
"""

from __future__ import annotations

import sqlite3
import threading
from dataclasses import dataclass
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id        INTEGER PRIMARY KEY,
    chat_id        INTEGER NOT NULL,
    sheet_id       TEXT,
    timezone       TEXT NOT NULL,
    digest_enabled INTEGER NOT NULL DEFAULT 1,
    digest_hour    INTEGER NOT NULL DEFAULT 8,
    digest_minute  INTEGER NOT NULL DEFAULT 0,
    created_at     TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


@dataclass
class User:
    user_id: int
    chat_id: int
    sheet_id: str | None
    timezone: str
    digest_enabled: bool
    digest_hour: int
    digest_minute: int


class Store:
    def __init__(self, path: Path | str):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock:
            self._db.executescript(SCHEMA)
            self._db.commit()

    @staticmethod
    def _row(r) -> User:
        return User(r[0], r[1], r[2], r[3], bool(r[4]), r[5], r[6])

    _COLS = "user_id, chat_id, sheet_id, timezone, digest_enabled, digest_hour, digest_minute"

    def get(self, user_id: int) -> User | None:
        with self._lock:
            r = self._db.execute(f"SELECT {self._COLS} FROM users WHERE user_id=?", (user_id,)).fetchone()
        return self._row(r) if r else None

    def all(self) -> list[User]:
        with self._lock:
            rows = self._db.execute(f"SELECT {self._COLS} FROM users").fetchall()
        return [self._row(r) for r in rows]

    def count(self) -> int:
        with self._lock:
            return self._db.execute("SELECT COUNT(*) FROM users").fetchone()[0]

    def upsert(self, user_id: int, chat_id: int, timezone: str, hour: int, minute: int) -> User:
        with self._lock:
            self._db.execute(
                "INSERT INTO users (user_id, chat_id, timezone, digest_hour, digest_minute) "
                "VALUES (?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET chat_id=excluded.chat_id",
                (user_id, chat_id, timezone, hour, minute),
            )
            self._db.commit()
        user = self.get(user_id)
        assert user is not None
        return user

    def set_sheet(self, user_id: int, sheet_id: str | None) -> None:
        self._update(user_id, "sheet_id", sheet_id)

    def set_timezone(self, user_id: int, tz: str) -> None:
        self._update(user_id, "timezone", tz)

    def set_digest_enabled(self, user_id: int, enabled: bool) -> None:
        self._update(user_id, "digest_enabled", int(enabled))

    def set_digest_time(self, user_id: int, hour: int, minute: int) -> None:
        with self._lock:
            self._db.execute(
                "UPDATE users SET digest_hour=?, digest_minute=? WHERE user_id=?",
                (hour, minute, user_id),
            )
            self._db.commit()

    def delete(self, user_id: int) -> None:
        with self._lock:
            self._db.execute("DELETE FROM users WHERE user_id=?", (user_id,))
            self._db.commit()

    def _update(self, user_id: int, column: str, value) -> None:
        assert column in {"sheet_id", "timezone", "digest_enabled"}
        with self._lock:
            self._db.execute(f"UPDATE users SET {column}=? WHERE user_id=?", (value, user_id))
            self._db.commit()
