"""Drive the real handlers with mocked Telegram objects and a fake sheet."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from bot import schema as S
from bot.config import Config
from bot.handlers import add as add_h
from bot.handlers import browse, card, onboarding
from bot.keyboards import ref
from bot.services import Services
from bot.sheets import Tracker
from bot.store import Store

from .conftest import FakeBackend

UID = 42


@pytest.fixture
def env(tmp_path):
    cfg = Config(
        token="1:x", service_account_info={"client_email": "bot@p.iam"}, database_path=tmp_path / "d.db"
    )
    store = Store(":memory:")
    store.upsert(UID, 1, "UTC", 8, 0)
    store.set_sheet(UID, "sheetid")
    svc = Services(cfg, store)
    backend = FakeBackend()
    tracker = Tracker(backend, ttl=0)
    svc.cache._items[(UID, "sheetid")] = tracker
    return SimpleNamespace(svc=svc, backend=backend, tracker=tracker)


def make_update(text=None, data=None):
    msg = SimpleNamespace(text=text, reply_text=AsyncMock())
    q = None
    if data is not None:
        q = SimpleNamespace(
            data=data,
            answer=AsyncMock(),
            edit_message_text=AsyncMock(),
            edit_message_reply_markup=AsyncMock(),
            message=msg,
        )
    return SimpleNamespace(
        effective_user=SimpleNamespace(id=UID),
        effective_chat=SimpleNamespace(id=1),
        effective_message=msg,
        callback_query=q,
    )


def make_ctx(env, args=None):
    app = SimpleNamespace(bot_data={"svc": env.svc}, job_queue=None)
    return SimpleNamespace(application=app, args=args or [], user_data={})


def run(coro):
    return asyncio.run(coro)


def seed(env, today, **extra):
    return env.tracker.add("M", {S.COL_NAME: "Dr. Ada Lovelace", S.COL_UNIVERSITY: "Uni X", **extra}, today)


def test_contacted_button_updates_sheet_and_card(env, today, monkeypatch):
    monkeypatch.setattr(Services, "today_for", staticmethod(lambda user: today))
    p = seed(env, today)
    t, r, k = ref(p)
    upd, ctx = make_update(data=f"a:ct:{t}:{r}:{k}"), make_ctx(env)
    run(card.action_cb(upd, ctx))
    upd.callback_query.edit_message_text.assert_awaited()
    row = env.tracker.get("M", r)
    assert row.get(S.COL_CONTACTED) == "Yes" and row.get(S.COL_RESPONSE_STATUS) == "Waiting"
    assert row.get(S.COL_REMINDER_DATE) == "2026-12-16"


def test_reply_menu_then_positive(env, today, monkeypatch):
    monkeypatch.setattr(Services, "today_for", staticmethod(lambda user: today))
    p = seed(env, today)
    t, r, k = ref(p)
    run(card.menu_cb(make_update(data=f"m:reply:{t}:{r}:{k}"), make_ctx(env)))
    run(card.action_cb(make_update(data=f"a:rs:{t}:{r}:{k}:pos"), make_ctx(env)))
    assert env.tracker.get("M", r).get(S.COL_RESPONSE_STATUS) == "Positive"


def test_stale_button_after_sort_is_refused(env, today):
    p = seed(env, today)
    t, r, k = ref(p)
    env.backend.set_named(S.MASTERS, r, {S.COL_NAME: "Moved Row"})
    upd = make_update(data=f"a:ct:{t}:{r}:{k}")
    run(card.action_cb(upd, make_ctx(env)))
    upd.callback_query.answer.assert_awaited()
    assert "changed" in upd.callback_query.answer.await_args.args[0]
    assert env.tracker.get("M", r, None).get(S.COL_CONTACTED) != "Yes"


def test_find_single_match_opens_card(env, today, monkeypatch):
    monkeypatch.setattr(Services, "today_for", staticmethod(lambda user: today))
    seed(env, today, **{S.COL_AREA: "VLSI"})
    upd = make_update()
    run(browse.find_cmd(upd, make_ctx(env, ["vlsi"])))
    assert "Ada Lovelace" in upd.effective_message.reply_text.await_args.args[0]


def test_find_no_match(env, today):
    upd = make_update()
    run(browse.find_cmd(upd, make_ctx(env, ["zzz"])))
    assert "No professor" in upd.effective_message.reply_text.await_args.args[0]


def test_note_flow_and_formula_safety(env, today, monkeypatch):
    monkeypatch.setattr(Services, "today_for", staticmethod(lambda user: today))
    p = seed(env, today)
    ctx = make_ctx(env)
    run(card.note_cb(make_update(data=f"n:{p.track}:{p.row}:{p.key}"), ctx))
    run(onboarding.on_text(make_update(text='=IMPORTXML("http://evil")'), ctx))
    notes = env.tracker.get("M", p.row).get(S.COL_NOTES)
    assert notes.startswith("[2026-12-09] =IMPORTXML")  # date prefix keeps it text


def test_unauthorised_user_blocked(env, today):
    env.svc.config = Config(token="1:x", service_account_info={}, allowed_user_ids=frozenset({1}))
    upd = make_update()
    run(browse.stats_cmd(upd, make_ctx(env)))
    assert "private" in upd.effective_message.reply_text.await_args.args[0]


def test_unconnected_user_is_told_to_connect(env):
    env.svc.store.set_sheet(UID, None)
    upd = make_update()
    run(browse.stats_cmd(upd, make_ctx(env)))
    assert "/connect" in upd.effective_message.reply_text.await_args.args[0]


def test_rate_limit(env):
    for _ in range(40):
        assert env.svc.rate_ok(UID)
    assert not env.svc.rate_ok(UID)


def test_add_flow_end_to_end(env, today, monkeypatch):
    monkeypatch.setattr(Services, "today_for", staticmethod(lambda user: today))
    ctx = make_ctx(env)
    assert run(add_h.start_add(make_update(), ctx)) == add_h.TRACK
    run(add_h.got_track(make_update(data="addt:D"), ctx))
    run(add_h.got_name(make_update(text="Prof Grace Hopper"), ctx))
    run(add_h.got_uni(make_update(text="Navy Tech"), ctx))
    run(add_h.got_country(make_update(text="USA"), ctx))
    run(add_h.got_field(make_update(data="addf:both"), ctx))
    assert run(add_h.got_email(make_update(text="not-an-email"), ctx)) == add_h.EMAIL
    run(add_h.got_email(make_update(text="Grace@Navy.EDU"), ctx))
    run(add_h.got_area(make_update(text="Compilers"), ctx))
    prof = env.tracker.professors("D")[0]
    assert prof.name == "Prof Grace Hopper" and prof.get(S.COL_EMAIL) == "grace@navy.edu"
    assert prof.get(S.COL_FIELD) == "CE / EE" and prof.get(S.COL_DEGREE) == "PhD"
    assert prof.get(S.COL_SOURCE) == "Telegram bot"


def test_timezone_and_digest_commands(env):
    ctx = make_ctx(env, ["Asia/Tehran"])
    run(onboarding.timezone_cmd(make_update(), ctx))
    assert env.svc.store.get(UID).timezone == "Asia/Tehran"
    bad = make_update()
    run(onboarding.timezone_cmd(bad, make_ctx(env, ["Mars/Base"])))
    assert "Unknown timezone" in bad.effective_message.reply_text.await_args.args[0]
    run(onboarding.digest_cmd(make_update(), make_ctx(env, ["07:45"])))
    u = env.svc.store.get(UID)
    assert (u.digest_hour, u.digest_minute) == (7, 45)
    run(onboarding.digest_cmd(make_update(), make_ctx(env, ["off"])))
    assert not env.svc.store.get(UID).digest_enabled


def test_disconnect_deletes_user(env):
    upd = make_update(data="dc:yes")
    ctx = make_ctx(env)
    ctx.application.job_queue = SimpleNamespace(get_jobs_by_name=lambda n: [])
    run(onboarding.disconnect_cb(upd, ctx))
    assert env.svc.store.get(UID) is None
