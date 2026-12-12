"""Runtime configuration, read from environment variables (see .env.example)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import time


class ConfigError(RuntimeError):
    """Raised when required configuration is missing or invalid."""


def _int_set(name: str, value: str) -> frozenset[int]:
    out: set[int] = set()
    for part in value.replace(";", ",").split(","):
        part = part.strip()
        if part:
            try:
                out.add(int(part))
            except ValueError as exc:
                raise ConfigError(f"{name} contains a non-integer: {part!r}") from exc
    return frozenset(out)


def parse_hhmm(value: str) -> time:
    try:
        hh, mm = value.strip().split(":")
        return time(int(hh), int(mm))
    except Exception as exc:  # noqa: BLE001
        raise ConfigError(f"Invalid time {value!r}, expected HH:MM") from exc


def _int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be a whole number") from exc


@dataclass(frozen=True)
class Config:
    token: str
    database_url: str = field(repr=False)
    admin_ids: frozenset[int] = frozenset()
    allowed_user_ids: frozenset[int] = frozenset()
    max_users: int = 0
    mod_chat_id: int | None = None
    submission_daily_limit: int = 30
    max_pending_per_user: int = 100
    db_pool_max: int = 4
    openalex_enabled: bool = True
    openalex_mailto: str | None = None
    openalex_refresh_days: int = 30
    openalex_batch: int = 40
    pagefetch_enabled: bool = True
    pagefetch_per_hour: int = 10
    proxy_url: str | None = field(default=None, repr=False)
    default_timezone: str = "UTC"
    default_digest_time: time = time(8, 0)
    log_level: str = "INFO"

    @property
    def is_public(self) -> bool:
        return not self.allowed_user_ids


def load_config() -> Config:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise ConfigError("TELEGRAM_BOT_TOKEN is not set")
    database_url = os.environ.get("DATABASE_URL", "").strip()
    if not database_url:
        raise ConfigError("DATABASE_URL is not set (e.g. postgresql://user:pass@localhost/daneshvar)")
    admins = _int_set("ADMIN_USER_IDS", os.environ.get("ADMIN_USER_IDS", ""))
    if not admins:
        raise ConfigError(
            "ADMIN_USER_IDS is empty. New professors and universities are reviewed before they become "
            "public, so at least one admin Telegram id is required."
        )
    mod_chat = os.environ.get("MOD_CHAT_ID", "").strip()
    return Config(
        token=token,
        database_url=database_url,
        admin_ids=admins,
        allowed_user_ids=_int_set("ALLOWED_USER_IDS", os.environ.get("ALLOWED_USER_IDS", "")),
        max_users=_int("MAX_USERS", 0),
        mod_chat_id=int(mod_chat) if mod_chat else None,
        submission_daily_limit=_int("SUBMISSION_DAILY_LIMIT", 30),
        max_pending_per_user=_int("MAX_PENDING_PER_USER", 100),
        db_pool_max=_int("DB_POOL_MAX", 4),
        openalex_enabled=os.environ.get("OPENALEX_ENABLED", "true").strip().lower()
        not in {"0", "false", "no", "off"},
        openalex_mailto=os.environ.get("OPENALEX_MAILTO", "").strip() or None,
        openalex_refresh_days=_int("OPENALEX_REFRESH_DAYS", 30),
        openalex_batch=_int("OPENALEX_BATCH", 40),
        pagefetch_enabled=os.environ.get("PAGEFETCH_ENABLED", "true").strip().lower()
        not in {"0", "false", "no", "off"},
        pagefetch_per_hour=_int("PAGEFETCH_PER_HOUR", 10),
        proxy_url=os.environ.get("TELEGRAM_PROXY_URL", "").strip() or None,
        default_timezone=os.environ.get("DEFAULT_TIMEZONE", "UTC").strip() or "UTC",
        default_digest_time=parse_hhmm(os.environ.get("DEFAULT_DIGEST_TIME", "08:00")),
        log_level=os.environ.get("LOG_LEVEL", "INFO").upper(),
    )
