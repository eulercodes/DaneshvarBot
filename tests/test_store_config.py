import json

import pytest

from bot.config import ConfigError, load_config, parse_hhmm
from bot.store import Store


def test_store_roundtrip():
    s = Store(":memory:")
    u = s.upsert(1, 10, "UTC", 8, 0)
    assert u.sheet_id is None and u.digest_enabled
    s.set_sheet(1, "abc")
    s.set_digest_time(1, 9, 30)
    s.set_timezone(1, "Asia/Tehran")
    s.set_digest_enabled(1, False)
    u = s.get(1)
    assert (u.sheet_id, u.digest_hour, u.digest_minute, u.timezone, u.digest_enabled) == (
        "abc",
        9,
        30,
        "Asia/Tehran",
        False,
    )
    assert s.count() == 1
    s.delete(1)
    assert s.get(1) is None


def test_upsert_keeps_existing_settings():
    s = Store(":memory:")
    s.upsert(1, 10, "UTC", 8, 0)
    s.set_sheet(1, "abc")
    s.upsert(1, 11, "UTC", 8, 0)
    u = s.get(1)
    assert u.sheet_id == "abc" and u.chat_id == 11


def test_parse_hhmm():
    assert parse_hhmm("08:30").minute == 30
    with pytest.raises(ConfigError):
        parse_hhmm("nope")


def test_config_requires_token(monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    with pytest.raises(ConfigError, match="TELEGRAM_BOT_TOKEN"):
        load_config()


def test_config_loads_inline_credentials(monkeypatch, tmp_path):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "1:x")
    monkeypatch.setenv("GOOGLE_SERVICE_ACCOUNT_INFO", json.dumps({"client_email": "bot@p.iam"}))
    monkeypatch.setenv("ALLOWED_USER_IDS", "5, 6")
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "d.db"))
    cfg = load_config()
    assert cfg.service_account_email == "bot@p.iam"
    assert cfg.allowed_user_ids == frozenset({5, 6}) and not cfg.is_public
    assert "private_key" not in repr(cfg)  # credentials never appear in reprs/logs


def test_config_bad_allowed_ids(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "1:x")
    monkeypatch.setenv("GOOGLE_SERVICE_ACCOUNT_INFO", "{}")
    monkeypatch.setenv("ALLOWED_USER_IDS", "abc")
    with pytest.raises(ConfigError):
        load_config()
