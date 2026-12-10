"""Button presses on a professor card: menus, status changes, notes and email drafts."""

from __future__ import annotations

from html import escape

from telegram import Update
from telegram.constants import ParseMode

from .. import actions
from ..emailtpl import TEMPLATES
from ..formatting import card, e
from ..keyboards import card_keyboard, menu_keyboard
from .common import Ctx, connected, guarded, reply

TOASTS = {
    "ct": "Marked as contacted, reminder in 7 days",
    "fu": "Follow-up logged, reminder in 7 days",
    "rs": "Reply recorded",
    "sz": "Reminder moved",
    "nr": "Reminder cleared",
    "se": "Selection saved",
    "pr": "Priority saved",
    "sb": "Marked as submitted",
    "iv": "Marked as interview",
    "rz": "Result saved",
    "as": "Status saved",
}


@guarded
async def menu_cb(update: Update, context: Ctx):
    got = await connected(update, context)
    if got is None:
        return
    s, user, tracker = got
    _, menu, track, row, key = update.callback_query.data.split(":")
    prof = await s.run(tracker.get, track, int(row), key, False)
    await update.callback_query.answer()
    await update.callback_query.edit_message_reply_markup(menu_keyboard(menu, prof))


@guarded
async def action_cb(update: Update, context: Ctx):
    got = await connected(update, context)
    if got is None:
        return
    s, user, tracker = got
    parts = update.callback_query.data.split(":")
    _, code, track, row, key, *rest = parts
    arg = rest[0] if rest else None
    if code not in actions.ACTIONS:
        await update.callback_query.answer("Unknown action")
        return
    today = s.today_for(user)
    prof = await s.run(tracker.get, track, int(row), key)
    changes = actions.run(code, prof, today, arg)
    await s.run(tracker.update, prof, changes, today)
    prof = await s.run(tracker.get, track, int(row), key)
    await update.callback_query.answer(TOASTS.get(code, "Saved"))
    await update.callback_query.edit_message_text(
        card(prof, today),
        parse_mode=ParseMode.HTML,
        reply_markup=card_keyboard(prof),
        disable_web_page_preview=True,
    )


@guarded
async def note_cb(update: Update, context: Ctx):
    got = await connected(update, context)
    if got is None:
        return
    _, track, row, key = update.callback_query.data.split(":")
    context.user_data["note_for"] = (track, int(row), key)
    await update.callback_query.answer()
    await reply(
        update,
        "Send the note as your next message. It is appended to this professor's Notes with today's date.",
    )


@guarded
async def draft_cb(update: Update, context: Ctx):
    got = await connected(update, context)
    if got is None:
        return
    s, user, tracker = got
    _, tpl, track, row, key = update.callback_query.data.split(":")
    prof = await s.run(tracker.get, track, int(row), key, False)
    subject, body = TEMPLATES[tpl](prof)
    to = prof.get("Professor Email") or "(email missing)"
    await update.callback_query.answer()
    await reply(
        update,
        f"<b>To:</b> {e(to)}\n<b>Subject:</b> {e(subject)}\n\n<pre>{escape(body, quote=False)}</pre>\n"
        "Fill in the [brackets], personalise it, and send it from your own email. "
        "Then tap <b>Contacted</b> on the card.",
        parse_mode=ParseMode.HTML,
    )
