"""Drive the real handlers with mocked Telegram objects against a real PostgreSQL."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from bot import schema as S
from bot import scoring
from bot.config import Config
from bot.handlers import add as add_h
from bot.handlers import browse, card, catalog, moderation, onboarding
from bot.services import Services

from .conftest import approved_professor

W = scoring.Weights()


@pytest.fixture
def env(repo):
    cfg = Config(token="1:x", database_url="postgresql://x", admin_ids=frozenset({1}))
    return SimpleNamespace(svc=Services(cfg, repo), repo=repo, sent=[])


def update_for(uid, text=None, data=None):
    msg = SimpleNamespace(text=text, reply_text=AsyncMock(), reply_document=AsyncMock())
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
        effective_user=SimpleNamespace(id=uid, username=f"u{uid}"),
        effective_chat=SimpleNamespace(id=uid * 10),
        effective_message=msg,
        callback_query=q,
    )


def ctx_for(env, args=None):
    bot = SimpleNamespace(send_message=AsyncMock())
    app = SimpleNamespace(
        bot_data={"svc": env.svc},
        job_queue=SimpleNamespace(get_jobs_by_name=lambda n: [], run_daily=lambda *a, **k: None),
    )
    return SimpleNamespace(application=app, args=args or [], user_data={}, bot=bot)


def last_text(update):
    target = update.callback_query.message if update.callback_query else update.effective_message
    return target.reply_text.await_args.args[0]


async def test_signup_requires_consent(env, repo):
    ctx = ctx_for(env)
    upd = update_for(50)
    await onboarding.start(upd, ctx)
    assert "Welcome" in last_text(upd)
    blocked = update_for(50, text="x")
    await browse.stats_cmd(blocked, ctx)  # not consented yet
    assert "/start" in last_text(blocked)
    await onboarding.consent_cb(update_for(50, data="consent:yes"), ctx)
    assert (await repo.get_user(50)).consented
    ok = update_for(50)
    await browse.stats_cmd(ok, ctx)
    assert "not tracking" in last_text(ok)


async def test_banned_and_private_mode(env, repo, admin, alice):
    await repo.set_banned(admin.id, alice.id, True)
    upd = update_for(alice.id)
    await browse.stats_cmd(upd, ctx_for(env))
    assert "suspended" in last_text(upd)
    env.svc.config = Config(
        token="1:x", database_url="x", admin_ids=frozenset({1}), allowed_user_ids=frozenset({7})
    )
    upd = update_for(99)
    await browse.stats_cmd(upd, ctx_for(env))
    assert "private" in last_text(upd)


async def test_find_track_and_status_buttons(env, repo, admin, alice):
    pid = await approved_professor(repo, admin, research_area="VLSI")
    ctx = ctx_for(env)
    upd = update_for(alice.id)
    ctx.args = ["vlsi"]
    await browse.find_cmd(upd, ctx)
    kb = upd.effective_message.reply_text.await_args.kwargs["reply_markup"]
    assert kb.inline_keyboard[0][0].callback_data == f"p:{pid}"
    pub = update_for(alice.id, data=f"p:{pid}")
    await catalog.public_cb(pub, ctx)
    assert "Ada Lovelace" in last_text(pub)
    trk = update_for(alice.id, data=f"t:{pid}:M")
    await catalog.track_cb(trk, ctx)
    tid = (await repo.list_trackings(alice.id, W))[0].tid
    for data in (f"a:ct:{tid}", f"m:reply:{tid}", f"a:rs:{tid}:pos", f"a:fs:{tid}:9"):
        q = update_for(alice.id, data=data)
        await (card.menu_cb if data.startswith("m:") else card.action_cb)(q, ctx)
    p = await repo.get_tracking(alice.id, tid, W)
    assert p.get(S.COL_RESPONSE_STATUS) == "Positive" and p.get(S.COL_FIT) == "9"


async def test_cannot_use_someone_elses_buttons(env, repo, admin, alice, bob):
    pid = await approved_professor(repo, admin)
    tid, _ = await repo.track(alice.id, pid, "M")
    q = update_for(bob.id, data=f"a:ct:{tid}")
    await card.action_cb(q, ctx_for(env))
    q.callback_query.answer.assert_awaited()
    assert "not in your list" in q.callback_query.answer.await_args.args[0]
    assert (await repo.get_tracking(alice.id, tid, W)).get(S.COL_CONTACTED) == "No"
    n = update_for(bob.id, data=f"n:{tid}")
    await card.note_cb(n, ctx_for(env))
    d = update_for(bob.id, data=f"d:first:{tid}")
    await card.draft_cb(d, ctx_for(env))
    x = update_for(bob.id, data=f"x:{tid}:y")
    await card.untrack_cb(x, ctx_for(env))
    assert await repo.get_tracking(alice.id, tid, W) is not None


async def test_add_flow_creates_pending_entry_and_notifies_mods(env, repo, alice):
    env.svc.config = Config(token="1:x", database_url="x", admin_ids=frozenset({1}), mod_chat_id=-100)
    ctx = ctx_for(env)
    assert await add_h.start_add(update_for(alice.id), ctx) == add_h.TRACK
    await add_h.got_track(update_for(alice.id, data="addt:D"), ctx)
    assert await add_h.got_uni(update_for(alice.id, text="Navy Tech"), ctx) == add_h.COUNTRY
    await add_h.got_country(update_for(alice.id, text="USA"), ctx)
    assert await add_h.got_name(update_for(alice.id, text="Prof Grace Hopper"), ctx) == add_h.FIELD
    await add_h.got_field(update_for(alice.id, data="addf:both"), ctx)
    await add_h.got_area(update_for(alice.id, text="Compilers"), ctx)
    await add_h.skip_profile(update_for(alice.id), ctx)
    assert await add_h.got_email(update_for(alice.id, text="bad"), ctx) == add_h.EMAIL
    assert await add_h.got_email(update_for(alice.id, text="Grace@Navy.EDU"), ctx) == add_h.SOURCE
    done = update_for(alice.id)
    await add_h.got_source(update_for(alice.id, text="navy.edu/grace"), ctx)
    assert await repo.queue_count() == 1
    ctx.bot.send_message.assert_awaited()  # moderators were pinged
    prof = (await repo.list_trackings(alice.id, W))[0]
    assert (
        prof.track == "D" and prof.get(S.COL_EMAIL) == "grace@navy.edu" and prof.get(S.COL_FIELD) == "CE / EE"
    )
    del done


async def test_add_flow_offers_existing_professor(env, repo, admin, alice):
    await approved_professor(repo, admin, name="Dr. Ada Lovelace", uni="Uni X", country="Germany")
    ctx = ctx_for(env)
    await add_h.start_add(update_for(alice.id), ctx)
    await add_h.got_track(update_for(alice.id, data="addt:M"), ctx)
    await add_h.got_uni(update_for(alice.id, text="uni x"), ctx)
    uid = (await repo.search_universities(alice.id, "uni x"))[0]["id"]
    await add_h.pick_uni(update_for(alice.id, data=f"addu:{uid}"), ctx)
    state = await add_h.got_name(update_for(alice.id, text="Ada Lovelace"), ctx)
    assert state == add_h.SIMILAR
    pid = (await repo.search_professors(alice.id, "ada"))[0]["id"]
    await add_h.pick_similar(update_for(alice.id, data=f"adds:{pid}"), ctx)
    assert (await repo.list_trackings(alice.id, W))[0].pid == pid
    assert await repo.queue_count() == 0  # nothing new was submitted


async def test_moderation_flow_and_notifications(env, repo, admin, alice, bob):
    uid, _ = await repo.create_university(alice, "Uni M", "Mali")
    pid, _ = await repo.create_professor(
        alice, uid, "Prof Pending", {"email": "p@m.ml", "email_source_url": "https://m.ml/p"}
    )
    ctx = ctx_for(env)
    denied = update_for(bob.id)
    await moderation.queue_cmd(denied, ctx)
    assert "Moderators only" in last_text(denied)
    q = update_for(admin.id)
    await moderation.queue_cmd(q, ctx)
    assert "Prof Pending" in last_text(q) and "p@m.ml" in last_text(q)
    ok = update_for(admin.id, data=f"q:p:{pid}:ok")
    await moderation.queue_cb(ok, ctx)
    assert (await repo.get_catalog_professor(bob.id, pid))["email"] == "p@m.ml"
    sent = ctx.bot.send_message.await_args
    assert sent.args[0] == alice.chat_id and "approved" in sent.args[1]
    again = update_for(admin.id, data=f"q:p:{pid}:ok")
    await moderation.queue_cb(again, ctx)
    assert "Already handled" in again.callback_query.answer.await_args.args[0]


async def test_rejection_notifies_with_reason(env, repo, admin, alice):
    uid, _ = await repo.create_university(alice, "Uni R", "Rwanda")
    pid, _ = await repo.create_professor(alice, uid, "Prof Spam", {})
    ctx = ctx_for(env)
    await moderation.queue_cb(update_for(admin.id, data=f"q:p:{pid}:no"), ctx)
    await moderation.queue_cb(update_for(admin.id, data=f"qr:p:{pid}:spam"), ctx)
    msg = ctx.bot.send_message.await_args.args[1]
    assert "not accepted" in msg and "spam" in msg


async def test_admin_commands_need_admin(env, repo, admin, alice, bob):
    ctx = ctx_for(env, [str(bob.id)])
    nope = update_for(alice.id)
    await moderation.promote(nope, ctx)
    assert "Admins only" in last_text(nope)
    ok = update_for(admin.id)
    await moderation.promote(ok, ctx)
    assert (await repo.get_user(bob.id)).role == "moderator"
    await moderation.ban(update_for(admin.id), ctx_for(env, [str(bob.id), "spam"]))
    assert (await repo.get_user(bob.id)).banned


async def test_delete_account_flow(env, repo, admin, alice):
    pid = await approved_professor(repo, admin)
    tid, _ = await repo.track(alice.id, pid, "M")
    await onboarding.delete_cb(update_for(alice.id, data="dc:yes"), ctx_for(env))
    assert await repo.get_user(alice.id) is None and await repo.get_tracking(alice.id, tid, W) is None


async def test_weights_and_digest_commands(env, repo, alice):
    ctx = ctx_for(env, ["50", "20", "10", "10", "10"])
    await onboarding.weights_cmd(update_for(alice.id), ctx)
    assert (await repo.get_user(alice.id)).scoring_weights.fit == 0.5
    bad = update_for(alice.id)
    await onboarding.weights_cmd(bad, ctx_for(env, ["1", "2"]))
    assert "Send 5" in last_text(bad)
    await onboarding.weights_cmd(update_for(alice.id), ctx_for(env, ["reset"]))
    assert (await repo.get_user(alice.id)).weights is None
    await onboarding.digest_cmd(update_for(alice.id), ctx_for(env, ["07:45"]))
    u = await repo.get_user(alice.id)
    assert (u.digest_hour, u.digest_minute) == (7, 45)
    await onboarding.timezone_cmd(update_for(alice.id), ctx_for(env, ["Asia/Tehran"]))
    assert (await repo.get_user(alice.id)).timezone == "Asia/Tehran"


async def test_change_request_conversation(env, repo, admin, alice):
    pid = await approved_professor(repo, admin)
    ctx = ctx_for(env)
    assert await catalog.start_edit(update_for(alice.id, data=f"e:{pid}"), ctx) == catalog.PICK
    await catalog.pick_field(update_for(alice.id, data="ef:h"), ctx)
    assert await catalog.got_value(update_for(alice.id, text="lots"), ctx) == catalog.VALUE
    assert await catalog.got_value(update_for(alice.id, text="21"), ctx) == catalog.SOURCE
    await catalog.got_source(update_for(alice.id, text="https://scholar.example/x"), ctx)
    item = await repo.next_queue_item()
    assert item.kind == "c" and item.data["new_value"] == "21"
