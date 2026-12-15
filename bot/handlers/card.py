"""Button presses on a tracked professor: menus, status changes, notes and email drafts."""

from __future__ import annotations

import time
from html import escape

from telegram import InlineKeyboardMarkup as Markup
from telegram import Update
from telegram.constants import ParseMode

from .. import actions, colmap
from ..emailtpl import TEMPLATES
from ..formatting import card, e
from ..keyboards import card_keyboard, menu_keyboard, program_menu
from .common import Ctx, guarded, reply, svc

TOASTS = {
    "ct": "Marked as contacted, reminder in 7 days",
    "fu": "Follow-up logged, reminder in 7 days",
    "rs": "Reply recorded",
    "sz": "Reminder moved",
    "nr": "Reminder cleared",
    "se": "Selection saved",
    "pr": "Priority saved",
    "fs": "Fit score saved",
    "sb": "Marked as submitted",
    "iv": "Marked as interview",
    "rz": "Result saved",
    "as": "Status saved",
}


async def _owned(update: Update, context: Ctx, user, tid: int):
    prof = await svc(context).repo.get_tracking(user.id, tid, user.scoring_weights)
    if prof is None:
        await update.callback_query.answer("That professor is not in your list any more.")
    return prof


@guarded
async def menu_cb(update: Update, context: Ctx, user):
    _, menu, tid = update.callback_query.data.split(":")
    prof = await _owned(update, context, user, int(tid))
    if prof is None:
        return
    await update.callback_query.answer()
    if menu == "prog":
        programs = await svc(context).repo.programs_of(user.id, prof.uid, prof.track)
        await update.callback_query.edit_message_reply_markup(program_menu(prof, programs))
        return
    await update.callback_query.edit_message_reply_markup(menu_keyboard(menu, prof))


@guarded
async def action_cb(update: Update, context: Ctx, user):
    s = svc(context)
    _, code, tid, *rest = update.callback_query.data.split(":")
    arg = rest[0] if rest else None
    if code not in actions.ACTIONS:
        await update.callback_query.answer("Unknown action")
        return
    prof = await _owned(update, context, user, int(tid))
    if prof is None:
        return
    today = s.today_for(user)
    changes = actions.run(code, prof, today, arg)
    old = {c: prof.get(c) for c in changes if c in colmap.PRIVATE}
    await s.repo.update_tracking(user.id, int(tid), changes)
    context.user_data["undo"] = {"tid": int(tid), "old": old, "at": time.monotonic()}
    prof = await s.repo.get_tracking(user.id, int(tid), user.scoring_weights)
    await update.callback_query.answer(TOASTS.get(code, "Saved"))
    await update.callback_query.edit_message_text(
        card(prof, today),
        parse_mode=ParseMode.HTML,
        reply_markup=card_keyboard(prof, undo=True),
        disable_web_page_preview=True,
    )


@guarded
async def note_cb(update: Update, context: Ctx, user):
    tid = int(update.callback_query.data.split(":")[1])
    if await _owned(update, context, user, tid) is None:
        return
    context.user_data["note_for"] = tid
    await update.callback_query.answer()
    await reply(
        update,
        "Send the note as your next message. It is appended to this professor's Notes with today's date.",
    )


@guarded
async def draft_cb(update: Update, context: Ctx, user):
    _, tpl, tid = update.callback_query.data.split(":")
    prof = await _owned(update, context, user, int(tid))
    if prof is None:
        return
    subject, body = TEMPLATES[tpl](prof)
    to = prof.get("Professor Email") or "(email not listed in the catalog)"
    await update.callback_query.answer()
    await reply(
        update,
        f"<b>To:</b> {e(to)}\n<b>Subject:</b> {e(subject)}\n\n<pre>{escape(body, quote=False)}</pre>\n"
        "Fill in the [brackets], personalise it, and send it from your own email. "
        "Then tap <b>Contacted</b> on the card.",
        parse_mode=ParseMode.HTML,
    )


@guarded
async def untrack_cb(update: Update, context: Ctx, user):
    _, tid, _ = update.callback_query.data.split(":")
    removed = await svc(context).repo.untrack(user.id, int(tid))
    await update.callback_query.answer("Removed from your list" if removed else "Already removed")
    if removed:
        await update.callback_query.edit_message_text(
            "Removed from your list. The catalog entry is untouched."
        )


UNDO_SECONDS = 600


@guarded
async def undo_cb(update: Update, context: Ctx, user):
    """Put back the values the last button press changed (within ten minutes)."""
    s = svc(context)
    tid = int(update.callback_query.data.split(":")[1])
    saved = context.user_data.get("undo")
    if not saved or saved["tid"] != tid or time.monotonic() - saved["at"] > UNDO_SECONDS:
        await update.callback_query.answer("Nothing to undo any more.")
        return
    restored = await s.repo.update_tracking(user.id, tid, saved["old"])
    context.user_data.pop("undo", None)
    if restored is None:
        await update.callback_query.answer("That professor is not in your list any more.")
        return
    prof = await s.repo.get_tracking(user.id, tid, user.scoring_weights)
    await update.callback_query.answer("Undone")
    await update.callback_query.edit_message_text(
        card(prof, s.today_for(user)),
        parse_mode=ParseMode.HTML,
        reply_markup=card_keyboard(prof),
        disable_web_page_preview=True,
    )


async def _drop_digest_row(update: Update, tid: int) -> None:
    """Remove a handled professor's row from the digest message, keeping the others."""
    q = update.callback_query
    markup = q.message.reply_markup if q.message else None
    if markup is None:
        return
    rows = [r for r in markup.inline_keyboard if not any(b.callback_data == f"c:{tid}" for b in r)]
    await q.edit_message_reply_markup(Markup(rows) if rows else None)


@guarded
async def digest_snooze_cb(update: Update, context: Ctx, user):
    s = svc(context)
    _, tid, days = update.callback_query.data.split(":")
    days = max(1, min(int(days), 30))
    prof = await _owned(update, context, user, int(tid))
    if prof is None:
        return
    await s.repo.update_tracking(user.id, int(tid), actions.snooze(prof, s.today_for(user), days))
    await update.callback_query.answer(f"Reminder moved {days} days")
    await _drop_digest_row(update, int(tid))


@guarded
async def digest_done_cb(update: Update, context: Ctx, user):
    s = svc(context)
    tid = int(update.callback_query.data.split(":")[1])
    prof = await _owned(update, context, user, tid)
    if prof is None:
        return
    await s.repo.update_tracking(user.id, tid, actions.followup(prof, s.today_for(user)))
    await update.callback_query.answer("Follow-up logged, reminder in 7 days")
    await _drop_digest_row(update, tid)
