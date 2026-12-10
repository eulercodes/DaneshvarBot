"""Runtime configuration, read from environment variables (see .env.example)."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import time
from pathlib import Path


class ConfigError(RuntimeError):
    """Raised when required configuration is missing or invalid."""


def _int_list(value: str) -> frozenset[int]:
    out: set[int] = set()
    for part in value.replace(";", ",").split(","):
        part = part.strip()
        if part:
            try:
                out.add(int(part))
            except ValueError as exc:
                raise ConfigError(f"ALLOWED_USER_IDS contains a non-integer: {part!r}") from exc
    return frozenset(out)


def parse_hhmm(value: str) -> time:
    try:
        hh, mm = value.strip().split(":")
        return time(int(hh), int(mm))
    except Exception as exc:
        raise ConfigError(f"Invalid time {value!r}, expected HH:MM") from exc


@dataclass(frozen=True)
class Config:
    token: str
    service_account_info: dict = field(repr=False)
    database_path: Path = Path("data/daneshvar.db")
    allowed_user_ids: frozenset[int] = frozenset()
    max_users: int = 0
    proxy_url: str | None = None
    default_timezone: str = "UTC"
    default_digest_time: time = time(8, 0)
    cache_ttl: int = 30
    log_level: str = "INFO"

    @property
    def service_account_email(self) -> str:
        return str(self.service_account_info.get("client_email", ""))

    @property
    def is_public(self) -> bool:
        return not self.allowed_user_ids


def _load_service_account() -> dict:
    raw = os.environ.get("GOOGLE_SERVICE_ACCOUNT_INFO", "").strip()
    if raw:
        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ConfigError("GOOGLE_SERVICE_ACCOUNT_INFO is not valid JSON") from exc
    path = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "service_account.json").strip()
    p = Path(path)
    if not p.is_file():
        raise ConfigError(
            f"Service account file not found at {path!r}. Set GOOGLE_SERVICE_ACCOUNT_JSON "
            "to its path, or GOOGLE_SERVICE_ACCOUNT_INFO to its JSON contents."
        )
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"{path} is not valid JSON") from exc


def load_config() -> Config:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise ConfigError("TELEGRAM_BOT_TOKEN is not set")
    return Config(
        token=token,
        service_account_info=_load_service_account(),
        database_path=Path(os.environ.get("DATABASE_PATH", "data/daneshvar.db")),
        allowed_user_ids=_int_list(os.environ.get("ALLOWED_USER_IDS", "")),
        max_users=int(os.environ.get("MAX_USERS", "0") or 0),
        proxy_url=os.environ.get("TELEGRAM_PROXY_URL", "").strip() or None,
        default_timezone=os.environ.get("DEFAULT_TIMEZONE", "UTC").strip() or "UTC",
        default_digest_time=parse_hhmm(os.environ.get("DEFAULT_DIGEST_TIME", "08:00")),
        cache_ttl=int(os.environ.get("CACHE_TTL_SECONDS", "30") or 30),
        log_level=os.environ.get("LOG_LEVEL", "INFO").upper(),
    )
