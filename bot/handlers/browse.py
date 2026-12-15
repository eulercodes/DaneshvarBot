"""Search the public catalog and view your own lists, stats and digest."""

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
from ..keyboards import card_keyboard, cb, digest_buttons, hit_buttons, list_keyboard
from ..models import Professor
from .common import Ctx, guarded, reply, svc

PAGE_SIZE = 6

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


async def _mine(update: Update, context: Ctx, user) -> list[Professor]:
    return await svc(context).repo.list_trackings(user.id, user.scoring_weights)


async def _send_filtered(update: Update, context: Ctx, user, flt: str, page: int = 0):
    today = svc(context).today_for(user)
    label, pred, key = FILTERS[flt]
    matches = sorted(
        (p for p in await _mine(update, context, user) if pred(p, today)), key=lambda p: key(p, today)
    )
    if not matches:
        text = f"Nothing under \u201c{label}\u201d right now."
        if update.callback_query:
            await update.callback_query.answer(text)
        else:
            await reply(update, text)
        return
    pages = max(1, math.ceil(len(matches) / PAGE_SIZE))
    page = min(max(page, 0), pages - 1)
    chunk = matches[page * PAGE_SIZE : (page + 1) * PAGE_SIZE]
    head = f"<b>{label}</b>: {len(matches)} found, page {page + 1}/{pages}"
    kb = list_keyboard(chunk, flt, page, pages)
    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.edit_message_text(head, parse_mode=ParseMode.HTML, reply_markup=kb)
    else:
        await reply(update, head, parse_mode=ParseMode.HTML, reply_markup=kb)


@guarded
async def list_cmd(update: Update, context: Ctx, user):
    if context.args and context.args[0].lower() in FILTERS:
        await _send_filtered(update, context, user, context.args[0].lower())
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
async def list_cb(update: Update, context: Ctx, user):
    _, flt, page = update.callback_query.data.split(":")
    if flt in FILTERS:
        await _send_filtered(update, context, user, flt, int(page))


@guarded
async def top_cmd(update: Update, context: Ctx, user):
    await _send_filtered(update, context, user, "top")


@guarded
async def deadlines_cmd(update: Update, context: Ctx, user):
    await _send_filtered(update, context, user, "dead")


@guarded
async def find_cmd(update: Update, context: Ctx, user):
    await run_find(update, context, user, " ".join(context.args or []).strip())


async def run_find(update: Update, context: Ctx, user, query: str):
    if not query:
        await reply(update, "Usage: /find <text>, for example /find munich or /find vlsi germany")
        return
    hits = await svc(context).repo.search_professors(user.id, query, limit=10)
    if not hits:
        await reply(update, "No professor in the catalog matches that. You can add one with /add.")
        return
    head = f"<b>{len(hits)} match(es)</b>. Tap one to see it or track it."
    await reply(update, head, parse_mode=ParseMode.HTML, reply_markup=Markup(hit_buttons(hits)))


@guarded
async def uni_cmd(update: Update, context: Ctx, user):
    query = " ".join(context.args).strip()
    if not query:
        await reply(update, "Usage: /uni <university or country>, for example /uni tehran")
        return
    repo = svc(context).repo
    unis = await repo.search_universities(user.id, query, limit=6)
    if not unis:
        await reply(update, "No university matches that.")
        return
    if len(unis) > 1:
        rows = [[Btn(f"{u['name']} ({u['country'] or '?'})", callback_data=cb("uv", u["id"]))] for u in unis]
        await reply(update, "Which university?", reply_markup=Markup(rows))
        return
    await _show_university(update, context, user, unis[0]["id"], unis[0]["name"])


async def _show_university(update: Update, context: Ctx, user, uid: int, name: str):
    hits = await svc(context).repo.professors_of(user.id, uid)
    if not hits:
        await reply(update, f"{name} has no professors in the catalog yet. Add one with /add.")
        return
    await reply(
        update,
        f"<b>{name}</b>: {len(hits)} professor(s)",
        parse_mode=ParseMode.HTML,
        reply_markup=Markup(hit_buttons(hits)),
    )


@guarded
async def university_cb(update: Update, context: Ctx, user):
    uid = int(update.callback_query.data.split(":")[1])
    await update.callback_query.answer()
    name = await svc(context).repo.university_name(user.id, uid)
    if name is None:
        await reply(update, "That university is not available.")
        return
    await _show_university(update, context, user, uid, name)


@guarded
async def open_card_cb(update: Update, context: Ctx, user):
    s = svc(context)
    tid = int(update.callback_query.data.split(":")[1])
    prof = await s.repo.get_tracking(user.id, tid, user.scoring_weights)
    if prof is None:
        await update.callback_query.answer("That professor is not in your list any more.")
        return
    await update.callback_query.answer()
    await reply(
        update,
        card(prof, s.today_for(user)),
        parse_mode=ParseMode.HTML,
        reply_markup=card_keyboard(prof),
        disable_web_page_preview=True,
    )


@guarded
async def today_cmd(update: Update, context: Ctx, user):
    s = svc(context)
    today = s.today_for(user)
    d = dg.build(await _mine(update, context, user), today)
    if d.empty:
        await reply(update, "Nothing needs attention today. Nice.")
        return
    kb = Markup(digest_buttons(d.focus(), today)) if d.focus() else None
    await reply(update, dg.render(d, today), parse_mode=ParseMode.HTML, reply_markup=kb)


@guarded
async def stats_cmd(update: Update, context: Ctx, user):
    profs = await _mine(update, context, user)
    if not profs:
        await reply(update, "You are not tracking anyone yet. Use /find or /add.")
        return
    await reply(update, stats(profs, svc(context).today_for(user)), parse_mode=ParseMode.HTML)


@guarded
async def catalog_cmd(update: Update, context: Ctx, user):
    st = await svc(context).repo.catalog_stats()
    lines = [
        "<b>The shared catalog</b>",
        f"{st['professors']} professors at {st['universities']} universities in {st['countries']} countries",
        f"{st['new_week']} added in the last 7 days; {st['linked']} have OpenAlex metrics",
    ]
    if st["top_countries"]:
        lines += [
            "",
            "Most listed countries: " + ", ".join(f"{r['country']} ({r['n']})" for r in st["top_countries"]),
        ]
    lines += ["", "Missing someone? /add helps everyone who applies next."]
    await reply(update, "\n".join(lines), parse_mode=ParseMode.HTML)
