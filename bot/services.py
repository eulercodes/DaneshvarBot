"""Shared services: configuration, repository, rate limiting and small helpers."""

from __future__ import annotations

import logging
import time
from collections import defaultdict, deque
from datetime import date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .config import Config
from .openalex import OpenAlexClient
from .pagefetch import PageFetcher
from .repo import Repo, UserRec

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
    def __init__(
        self,
        config: Config,
        repo: Repo,
        openalex: OpenAlexClient | None = None,
        fetcher: PageFetcher | None = None,
    ):
        self.config = config
        self.repo = repo
        self.openalex = openalex if config.openalex_enabled else None
        self.fetcher = fetcher if config.pagefetch_enabled else None
        self._fetches: dict[int, deque[float]] = defaultdict(deque)
        self._calls: dict[int, deque[float]] = defaultdict(deque)

    @staticmethod
    def today_for(user: UserRec) -> date:
        return datetime.now(ZoneInfo(user.timezone)).date()

    def is_allowed(self, user_id: int) -> bool:
        return (
            self.config.is_public
            or user_id in self.config.allowed_user_ids
            or user_id in self.config.admin_ids
        )

    def rate_ok(self, user_id: int) -> bool:
        now = time.monotonic()
        q = self._calls[user_id]
        while q and now - q[0] > RATE_LIMIT_WINDOW:
            q.popleft()
        if len(q) >= RATE_LIMIT_CALLS:
            return False
        q.append(now)
        return True

    def fetch_ok(self, user_id: int) -> bool:
        """Per-user limit on page lookups (default 10 per hour); staff are not exempt from politeness."""
        now = time.monotonic()
        q = self._fetches[user_id]
        while q and now - q[0] > 3600:
            q.popleft()
        if len(q) >= self.config.pagefetch_per_hour:
            return False
        q.append(now)
        return True
