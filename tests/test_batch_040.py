"""v0.4.0: menu, checklist, undo, digest quick actions, calendar export, catalog stats."""

import re
import time
from datetime import UTC, date, datetime
from types import SimpleNamespace

from telegram import InlineKeyboardMarkup as Markup

from bot import checklist, ical, menu, scoring
from bot import keyboards as K
from bot import schema as S
from bot.config import Config
from bot.handlers import browse, card, data, onboarding
from bot.handlers import menu as menu_h
from bot.models import Professor
from bot.services import Services

from .conftest import approved_professor
from .test_handlers import ctx_for, last_text, update_for

W = scoring.Weights()
TODAY = date(2026, 12, 9)


def env_for(repo, today=TODAY, **cfg):
    config = Config(token="1:x", database_url="postgresql://x", admin_ids=frozenset({1}), **cfg)
    svc = Services(config, repo)
    svc.today_for = lambda user: today  # fixed clock
    return SimpleNamespace(svc=svc, repo=repo)


async def tracked(repo, admin, user, name="Prof One", **changes):
    pid = await approved_professor(repo, admin, name=name)
    tid, _ = await repo.track(user.id, pid, "M")
    if changes:
        await repo.update_tracking(user.id, tid, changes)
    return tid


# --------------------------------------------------------------- checklist
def P(**data):
    return Professor("M", 1, {S.COL_NAME: "A", S.COL_UNIVERSITY: "U", **data})


def test_checklist_progress_and_rendering():
    empty = checklist.steps("UTC", "UTC", [])
    assert [s.done for s in empty] == [False, False, False, False] and not checklist.complete(empty)
    text = checklist.render(empty)
    assert "0 of 4" in text and "Next: Send /timezone" in text
    mid = checklist.steps("Asia/Tehran", "UTC", [P()])
    assert [s.done for s in mid] == [True, True, False, False]
    assert "Next: Open a professor and tap Contacted" in checklist.render(mid)
    full = checklist.steps(
        "Asia/Tehran", "UTC", [P(**{S.COL_CONTACTED: "Yes", S.COL_REMINDER_NEEDED: "Yes"})]
    )
    assert checklist.complete(full) and "Next:" not in checklist.render(full)
    assert checklist.steps("UTC", "UTC", [P(**{S.COL_DEADLINE: "2027-01-01"})])[3].done


async def test_start_and_checklist_command_guide_new_users(repo, alice):
    env = env_for(repo)
    upd = update_for(alice.id)
    await onboarding.start(upd, ctx_for(env))
    calls = upd.effective_message.reply_text.await_args_list
    assert calls[0].kwargs["reply_markup"].keyboard[0][0].text == "Today"  # menu keyboard attached
    assert "Getting started" in calls[1].args[0]
    again = update_for(alice.id)
    await onboarding.checklist_cmd(again, ctx_for(env))
    assert "0 of 4" in last_text(again)


# -------------------------------------------------------------------- menu
def test_menu_labels_match_the_router_pattern():
    kb = menu.keyboard()
    labels = [b.text for row in kb.keyboard for b in row]
    assert set(labels) == set(menu.LABELS) and kb.is_persistent
    assert all(re.match(menu.PATTERN, label) for label in labels)
    assert not re.match(menu.PATTERN, "Today please") and not re.match(menu.PATTERN, "find")


async def test_menu_buttons_run_the_matching_commands(repo, admin, alice):
    await tracked(repo, admin, alice, **{S.COL_REMINDER_NEEDED: "Yes", S.COL_REMINDER_DATE: "2026-12-01"})
    env = env_for(repo)
    ctx = ctx_for(env)
    today = update_for(alice.id, text="Today")
    await menu_h.menu_router(today, ctx)
    assert "Overdue reminders" in last_text(today)
    mine = update_for(alice.id, text="My list")
    await menu_h.menu_router(mine, ctx)
    assert "Which list?" in last_text(mine)
    stats = update_for(alice.id, text="Stats")
    await menu_h.menu_router(stats, ctx)
    assert "Professors: 1" in last_text(stats)
    helped = update_for(alice.id, text="Help")
    await menu_h.menu_router(helped, ctx)
    assert "Daily use" in last_text(helped)


async def test_find_button_asks_then_searches_the_next_message(repo, admin, alice):
    await approved_professor(repo, admin, research_area="VLSI")
    env = env_for(repo)
    ctx = ctx_for(env)
    ask = update_for(alice.id, text="Find")
    await menu_h.menu_router(ask, ctx)
    assert "What do you want to search" in last_text(ask) and ctx.user_data["awaiting_find"]
    answer = update_for(alice.id, text="vlsi")
    await onboarding.on_text(answer, ctx)
    assert "1 match" in last_text(answer) and "awaiting_find" not in ctx.user_data
    other = update_for(alice.id, text="random words")
    await onboarding.on_text(other, ctx)  # no longer waiting for a search
    assert "did not understand" in last_text(other)


async def test_hide_and_show_menu(repo, alice):
    ctx = ctx_for(env_for(repo))
    hide = update_for(alice.id)
    await menu_h.hidemenu_cmd(hide, ctx)
    assert hide.effective_message.reply_text.await_args.kwargs["reply_markup"].remove_keyboard
    show = update_for(alice.id)
    await menu_h.menu_cmd(show, ctx)
    assert show.effective_message.reply_text.await_args.kwargs["reply_markup"].keyboard


# -------------------------------------------------------------------- undo
async def test_undo_restores_exactly_what_the_button_changed(repo, admin, alice):
    tid = await tracked(repo, admin, alice, **{S.COL_PRIORITY: "Low"})
    env = env_for(repo)
    ctx = ctx_for(env)
    act = update_for(alice.id, data=f"a:ct:{tid}")
    await card.action_cb(act, ctx)
    kb = act.callback_query.edit_message_text.await_args.kwargs["reply_markup"]
    assert kb.inline_keyboard[0][0].callback_data == f"z:{tid}"  # undo offered right after a change
    changed = await repo.get_tracking(alice.id, tid, W)
    assert changed.get(S.COL_CONTACTED) == "Yes" and changed.get(S.COL_REMINDER_NEEDED) == "Yes"
    undo = update_for(alice.id, data=f"z:{tid}")
    await card.undo_cb(undo, ctx)
    back = await repo.get_tracking(alice.id, tid, W)
    assert back.get(S.COL_CONTACTED) == "No" and back.get(S.COL_REMINDER_NEEDED) == "No"
    assert back.get(S.COL_CONTACT_DATE) == "" and back.get(S.COL_PRIORITY) == "Low"  # untouched values stay
    assert undo.callback_query.answer.await_args.args[0] == "Undone"
    again = update_for(alice.id, data=f"z:{tid}")
    await card.undo_cb(again, ctx)  # only the last change can be undone, once
    assert "Nothing to undo" in again.callback_query.answer.await_args.args[0]


async def test_undo_expires_and_is_per_professor_and_per_user(repo, admin, alice, bob, monkeypatch):
    t1 = await tracked(repo, admin, alice)
    t2 = await tracked(repo, admin, alice, name="Prof Two")
    ctx = ctx_for(env_for(repo))
    await card.action_cb(update_for(alice.id, data=f"a:ct:{t1}"), ctx)
    wrong = update_for(alice.id, data=f"z:{t2}")
    await card.undo_cb(wrong, ctx)
    assert "Nothing to undo" in wrong.callback_query.answer.await_args.args[0]
    real = time.monotonic
    monkeypatch.setattr(card.time, "monotonic", lambda: real() + card.UNDO_SECONDS + 5)
    late = update_for(alice.id, data=f"z:{t1}")
    await card.undo_cb(late, ctx)
    assert "Nothing to undo" in late.callback_query.answer.await_args.args[0]
    monkeypatch.undo()  # back to the real clock so the next part reaches the ownership check
    # a fresh undo state naming alice's row cannot be used by bob to change it
    other_ctx = ctx_for(env_for(repo))
    other_ctx.user_data["undo"] = {"tid": t1, "old": {S.COL_CONTACTED: "No"}, "at": real()}
    sneaky = update_for(bob.id, data=f"z:{t1}")
    await card.undo_cb(sneaky, other_ctx)
    assert (await repo.get_tracking(alice.id, t1, W)).get(S.COL_CONTACTED) == "Yes"
    assert "not in your list" in sneaky.callback_query.answer.await_args.args[0]


# ------------------------------------------------------ digest quick actions
def digest_message(rows):
    return Markup(rows)


async def test_digest_buttons_snooze_and_follow_up_and_drop_their_rows(repo, admin, alice, bob):
    remind = {S.COL_REMINDER_NEEDED: "Yes", S.COL_REMINDER_DATE: "2026-12-01"}
    t1 = await tracked(repo, admin, alice, name="Prof One", **remind)
    t2 = await tracked(repo, admin, alice, name="Prof Two", **remind)
    profs = await repo.list_trackings(alice.id, W)
    rows = K.digest_buttons(profs, TODAY)
    assert [b.text for b in rows[0]][1:] == ["+3d", "Followed up"]
    ctx = ctx_for(env_for(repo))
    snooze = update_for(alice.id, data=f"ds:{t1}:3")
    snooze.callback_query.message.reply_markup = digest_message(rows)
    await card.digest_snooze_cb(snooze, ctx)
    assert (await repo.get_tracking(alice.id, t1, W)).get(S.COL_REMINDER_DATE) == "2026-12-12"
    left = snooze.callback_query.edit_message_reply_markup.await_args.args[0].inline_keyboard
    assert [r[0].callback_data for r in left] == [f"c:{t2}"]
    done = update_for(alice.id, data=f"dd:{t2}")
    done.callback_query.message.reply_markup = digest_message(left)
    await card.digest_done_cb(done, ctx)
    p2 = await repo.get_tracking(alice.id, t2, W)
    assert p2.get(S.COL_FOLLOWUP_COUNT) == "1" and p2.get(S.COL_REMINDER_DATE) == "2026-12-16"
    assert done.callback_query.edit_message_reply_markup.await_args.args[0] is None  # last row gone
    # nobody else can use someone's digest buttons
    attack = update_for(bob.id, data=f"ds:{t1}:30")
    await card.digest_snooze_cb(attack, ctx)
    assert (await repo.get_tracking(alice.id, t1, W)).get(S.COL_REMINDER_DATE) == "2026-12-12"


def test_digest_buttons_only_offer_quick_actions_for_due_reminders():
    due = Professor(
        "M",
        1,
        {
            S.COL_NAME: "A",
            S.COL_UNIVERSITY: "U",
            S.COL_REMINDER_NEEDED: "Yes",
            S.COL_REMINDER_DATE: "2026-12-09",
        },
    )
    later = Professor("M", 2, {S.COL_NAME: "B", S.COL_UNIVERSITY: "U", S.COL_DEADLINE: "2026-12-20"})
    rows = K.digest_buttons([due, later], TODAY)
    assert len(rows[0]) == 3 and len(rows[1]) == 1
    assert all(len(b.callback_data.encode()) <= 64 for r in rows for b in r)


# ---------------------------------------------------------------- calendar
def unfold(text):
    return text.replace("\r\n ", "").split("\r\n")


def test_ics_contains_only_open_upcoming_items():
    profs = [
        Professor(
            "M",
            1,
            {
                S.COL_NAME: "Ada, PhD",
                S.COL_UNIVERSITY: "Uni; X",
                S.COL_DEADLINE: "2026-12-20",
                S.COL_REMINDER_NEEDED: "Yes",
                S.COL_REMINDER_DATE: "2026-12-12",
            },
        ),
        Professor("M", 2, {S.COL_NAME: "Past", S.COL_UNIVERSITY: "U", S.COL_DEADLINE: "2026-11-01"}),
        Professor(
            "M",
            3,
            {S.COL_NAME: "Sent", S.COL_UNIVERSITY: "U", S.COL_DEADLINE: "2026-12-20", S.COL_SUBMITTED: "Yes"},
        ),
        Professor(
            "M",
            4,
            {
                S.COL_NAME: "Closed",
                S.COL_UNIVERSITY: "U",
                S.COL_DEADLINE: "2026-12-20",
                S.COL_APP_STATUS: "Rejected",
            },
        ),
        Professor(
            "M",
            5,
            {
                S.COL_NAME: "Off",
                S.COL_UNIVERSITY: "U",
                S.COL_REMINDER_NEEDED: "No",
                S.COL_REMINDER_DATE: "2026-12-12",
            },
        ),
    ]
    text, count = ical.build_ics(profs, TODAY, datetime(2026, 12, 9, tzinfo=UTC))
    lines = unfold(text)
    assert count == 2 and text.endswith("\r\n") and "\n" not in text.replace("\r\n", "")
    assert lines[0] == "BEGIN:VCALENDAR" and lines[-2] == "END:VCALENDAR"
    assert "UID:deadline-1@daneshvar" in lines and "UID:reminder-1@daneshvar" in lines
    assert "DTSTART;VALUE=DATE:20261220" in lines and "DTEND;VALUE=DATE:20261221" in lines
    assert "DTSTAMP:20261209T000000Z" in lines
    assert r"SUMMARY:Deadline: Uni\; X (Ada\, PhD)" in lines  # commas and semicolons escaped
    assert not any("Past" in x or "Sent" in x or "Closed" in x or "Off" in x for x in lines)


def test_ics_lines_are_folded_for_calendar_apps():
    long_name = "Prof " + "Ünïcödé" * 30
    text, _ = ical.build_ics(
        [Professor("M", 1, {S.COL_NAME: long_name, S.COL_UNIVERSITY: "U", S.COL_DEADLINE: "2026-12-20"})],
        TODAY,
    )
    physical = text.split("\r\n")
    assert all(len(x.encode()) <= 75 for x in physical)
    assert f"({long_name})" in "\n".join(unfold(text))  # folding never loses or splits characters


async def test_calendar_command_sends_a_file_or_explains(repo, admin, alice):
    env = env_for(repo)
    none = update_for(alice.id)
    await data.calendar_cmd(none, ctx_for(env))
    assert "no upcoming" in last_text(none)
    await tracked(repo, admin, alice, **{S.COL_DEADLINE: "2026-12-30"})
    upd = update_for(alice.id)
    await data.calendar_cmd(upd, ctx_for(env))
    call = upd.effective_message.reply_document.await_args
    assert call.kwargs["filename"] == "daneshvar-calendar.ics"
    content = call.args[0].read().decode()
    assert "BEGIN:VCALENDAR" in content and "DTSTART;VALUE=DATE:20261230" in content


# ----------------------------------------------------------- catalog stats
async def test_catalog_stats_count_only_public_data(repo, admin, alice):
    await approved_professor(repo, admin, name="Prof A", uni="Uni X", country="Germany")
    await approved_professor(repo, admin, name="Prof B", uni="Uni Y", country="Germany")
    uid, _ = await repo.create_university(alice, "Uni Z", "Spain")
    await repo.create_professor(alice, uid, "Prof Pending", {})  # pending: must not be counted
    st = await repo.catalog_stats()
    assert (st["professors"], st["universities"], st["countries"], st["new_week"]) == (2, 2, 1, 2)
    assert st["top_countries"] == [{"country": "Germany", "n": 2}]
    upd = update_for(alice.id)
    await browse.catalog_cmd(upd, ctx_for(env_for(repo)))
    text = last_text(upd)
    assert "2 professors at 2 universities in 1 countries" in text and "Germany (2)" in text
    assert "Spain" not in text and "alice" not in text.lower()
