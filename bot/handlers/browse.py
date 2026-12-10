"""Read-only views: /list, /find, /top, /today, /deadlines, /stats and professor cards."""

from __future__ import annotations

import math
from collections.abc import Callable
from datetime import date

from telegram import InlineKeyboardButton as Btn
from telegram import InlineKeyboardMarkup as Markup
from telegram import Update
from telegram.constants import ParseMode

from .. import digest as dg
from .. import schema as S
from ..formatting import card, stats
from ..keyboards import card_keyboard, cb, list_keyboard, open_buttons
from ..models import Professor
from .common import Ctx, connected, guarded, reply

PAGE_SIZE = 6

# filter code -> (label, predicate(prof, today), sort key)
FILTERS: dict[str, tuple[str, Callable[[Professor, date], bool], Callable[[Professor, date], object]]] = {
    "all": ("All", lambda p, t: True, lambda p, t: p.name.lower()),
    "top": ("Best score", lambda p, t: p.overall is not None, lambda p, t: -(p.overall or 0)),
    "sel": ("Selected", lambda p, t: p.is_yes(S.COL_SELECTED), lambda p, t: p.name.lower()),
    "new": (
        "Not contacted",
        lambda p, t: not p.is_yes(S.COL_CONTACTED) and not p.is_closed,
        lambda p, t: p.name.lower(),
    ),
    "wait": (
        "Waiting for reply",
        lambda p, t: p.awaiting_reply and not p.is_closed,
        lambda p, t: -(p.last_touch_age(t) or 0),
    ),
    "rem": (
        "Reminders due",
        lambda p, t: p.reminder_state(t) in {"due", "overdue"},
        lambda p, t: p.get(S.COL_REMINDER_DATE),
    ),
    "pos": (
        "Positive replies",
        lambda p, t: p.get(S.COL_RESPONSE_STATUS) == "Positive",
        lambda p, t: p.name.lower(),
    ),
    "dead": (
        "Deadlines",
        lambda p, t: (
            p.deadline_days(t) is not None and p.deadline_days(t) >= 0 and not p.submitted and not p.is_closed
        ),
        lambda p, t: p.deadline_days(t) or 0,
    ),
}


def _page(profs: list[Professor], flt: str, page: int, title: str):
    pages = max(1, math.ceil(len(profs) / PAGE_SIZE))
    page = min(max(page, 0), pages - 1)
    chunk = profs[page * PAGE_SIZE : (page + 1) * PAGE_SIZE]
    head = f"<b>{title}</b>: {len(profs)} found, page {page + 1}/{pages}"
    return head, list_keyboard(chunk, flt, page, pages)


async def _send_filtered(update: Update, context: Ctx, flt: str, page: int = 0):
    got = await connected(update, context)
    if got is None:
        return
    s, user, tracker = got
    today = s.today_for(user)
    label, pred, key = FILTERS[flt]
    profs = await s.run(tracker.professors)
    matches = sorted((p for p in profs if pred(p, today)), key=lambda p: key(p, today))
    if not matches:
        text = f"Nothing under \u201c{label}\u201d right now."
        if update.callback_query:
            await update.callback_query.answer(text)
        else:
            await reply(update, text)
        return
    head, kb = _page(matches, flt, page, label)
    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.edit_message_text(head, parse_mode=ParseMode.HTML, reply_markup=kb)
    else:
        await reply(update, head, parse_mode=ParseMode.HTML, reply_markup=kb)


@guarded
async def list_cmd(update: Update, context: Ctx):
    if context.args and context.args[0].lower() in FILTERS:
        await _send_filtered(update, context, context.args[0].lower())
        return
    rows, row = [], []
    for code, (label, _, _) in FILTERS.items():
        row.append(Btn(label, callback_data=cb("l", code, 0)))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    await reply(update, "Which list?", reply_markup=Markup(rows))


@guarded
async def list_cb(update: Update, context: Ctx):
    _, flt, page = update.callback_query.data.split(":")
    if flt in FILTERS:
        await _send_filtered(update, context, flt, int(page))


@guarded
async def top_cmd(update: Update, context: Ctx):
    await _send_filtered(update, context, "top")


@guarded
async def deadlines_cmd(update: Update, context: Ctx):
    await _send_filtered(update, context, "dead")


@guarded
async def find_cmd(update: Update, context: Ctx):
    query = " ".join(context.args).strip().lower()
    if not query:
        await reply(update, "Usage: /find <text>, for example /find munich or /find vlsi")
        return
    got = await connected(update, context)
    if got is None:
        return
    s, user, tracker = got
    profs = await s.run(tracker.professors)
    hay = (S.COL_NAME, S.COL_UNIVERSITY, S.COL_COUNTRY, S.COL_AREA, S.COL_KEYWORDS, S.COL_DEPARTMENT)
    matches = [p for p in profs if any(query in p.get(c).lower() for c in hay)]
    if not matches:
        await reply(update, "No professor matches that.")
        return
    if len(matches) == 1:
        await _show_card(update, matches[0], s.today_for(user))
        return
    matches.sort(key=lambda p, t: p.name.lower())
    head = f"<b>{len(matches)} matches</b>" + (" (showing 8)" if len(matches) > 8 else "")
    await reply(update, head, parse_mode=ParseMode.HTML, reply_markup=Markup(open_buttons(matches[:8])))


async def _show_card(update: Update, prof: Professor, today: date, edit: bool = False):
    text = card(prof, today)
    kb = card_keyboard(prof)
    if edit and update.callback_query:
        await update.callback_query.edit_message_text(
            text, parse_mode=ParseMode.HTML, reply_markup=kb, disable_web_page_preview=True
        )
    else:
        await reply(update, text, parse_mode=ParseMode.HTML, reply_markup=kb, disable_web_page_preview=True)


@guarded
async def open_card_cb(update: Update, context: Ctx):
    got = await connected(update, context)
    if got is None:
        return
    s, user, tracker = got
    _, track, row, key = update.callback_query.data.split(":")
    prof = await s.run(tracker.get, track, int(row), key)
    await update.callback_query.answer()
    await _show_card(update, prof, s.today_for(user))


@guarded
async def today_cmd(update: Update, context: Ctx):
    got = await connected(update, context)
    if got is None:
        return
    s, user, tracker = got
    today = s.today_for(user)
    profs = await s.run(tracker.professors, None, True)
    d = dg.build(profs, today)
    if d.empty:
        await reply(update, "Nothing needs attention today. Nice.")
        return
    kb = Markup(open_buttons(d.focus())) if d.focus() else None
    await reply(update, dg.render(d, today), parse_mode=ParseMode.HTML, reply_markup=kb)


@guarded
async def stats_cmd(update: Update, context: Ctx):
    got = await connected(update, context)
    if got is None:
        return
    s, user, tracker = got
    profs = await s.run(tracker.professors, None, True)
    if not profs:
        await reply(update, "No professors yet. Use /add to add the first one.")
        return
    await reply(update, stats(profs, s.today_for(user)), parse_mode=ParseMode.HTML)
