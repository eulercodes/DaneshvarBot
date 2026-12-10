"""Shared services: config, store, Google client and per-user trackers."""

from __future__ import annotations

import asyncio
import logging
import time
from collections import defaultdict, deque
from datetime import date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .config import Config
from .sheets import (
    GspreadBackend,
    Tracker,
    TrackerCache,
    TrackerError,
    validate_backend,
)
from .store import Store, User

log = logging.getLogger(__name__)

RATE_LIMIT_CALLS = 40
RATE_LIMIT_WINDOW = 60.0


def valid_timezone(name: str) -> bool:
    try:
        ZoneInfo(name)
        return True
    except (ZoneInfoNotFoundError, ValueError, OSError):
        return False


class Services:
    def __init__(self, config: Config, store: Store):
        self.config = config
        self.store = store
        self._client = None
        self.cache = TrackerCache(self._make_tracker)
        self._calls: dict[int, deque[float]] = defaultdict(deque)

    # ---- Google ----
    def client(self):
        if self._client is None:
            import gspread

            self._client = gspread.service_account_from_dict(self.config.service_account_info)
        return self._client

    def _open_backend(self, sheet_id: str) -> GspreadBackend:
        import gspread

        try:
            spreadsheet = self.client().open_by_key(sheet_id)
        except gspread.exceptions.SpreadsheetNotFound as exc:
            raise TrackerError(self.share_hint()) from exc
        except gspread.exceptions.APIError as exc:
            status = getattr(getattr(exc, "response", None), "status_code", 0)
            if status in (403, 404):
                raise TrackerError(self.share_hint()) from exc
            if status == 429:
                raise TrackerError("Google is rate limiting requests. Wait a minute and retry.") from exc
            raise
        return GspreadBackend(spreadsheet)

    def share_hint(self) -> str:
        return (
            "I cannot open that sheet. Share it with this address as Editor, then try again:\n"
            f"{self.config.service_account_email}"
        )

    def _make_tracker(self, sheet_id: str) -> Tracker:
        return Tracker(self._open_backend(sheet_id), ttl=self.config.cache_ttl)

    def tracker_for(self, user: User) -> Tracker:
        if not user.sheet_id:
            raise TrackerError("No sheet connected yet. Use /connect.")
        return self.cache.get(user.user_id, user.sheet_id)

    def connect_sync(self, user_id: int, sheet_id: str) -> dict[str, int]:
        """Open and validate a sheet. Returns professor counts per tab."""
        backend = self._open_backend(sheet_id)
        validate_backend(backend)
        self.cache.drop(user_id)
        tracker = Tracker(backend, ttl=self.config.cache_ttl)
        counts: dict[str, int] = {}
        for prof in tracker.professors():
            counts[prof.track] = counts.get(prof.track, 0) + 1
        return counts

    # ---- helpers ----
    @staticmethod
    async def run(fn, *args):
        """Run blocking Google calls off the event loop."""
        return await asyncio.to_thread(fn, *args)

    @staticmethod
    def today_for(user: User) -> date:
        return datetime.now(ZoneInfo(user.timezone)).date()

    def is_allowed(self, user_id: int) -> bool:
        return self.config.is_public or user_id in self.config.allowed_user_ids

    def rate_ok(self, user_id: int) -> bool:
        now = time.monotonic()
        q = self._calls[user_id]
        while q and now - q[0] > RATE_LIMIT_WINDOW:
            q.popleft()
        if len(q) >= RATE_LIMIT_CALLS:
            return False
        q.append(now)
        return True
