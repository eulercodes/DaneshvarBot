"""Public catalog pages, tracking, and correction/report suggestions."""

from __future__ import annotations

from telegram import InlineKeyboardButton as Btn
from telegram import InlineKeyboardMarkup as Markup
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import CallbackQueryHandler, CommandHandler, ConversationHandler, MessageHandler, filters

from .. import validation as V
from ..formatting import card, public_card
from ..keyboards import card_keyboard, cb, public_keyboard
from .common import Ctx, guard, guarded, reply, svc
from .moderation import announce_submission

PICK, VALUE, SOURCE, REASON = range(4)


async def send_public_page(update: Update, context: Ctx, user, pid: int) -> bool:
    s = svc(context)
    view = await s.repo.get_catalog_professor(user.id, pid)
    if view is None:
        return False
    papers = await s.repo.papers_for(user.id, pid)
    await reply(
        update,
        public_card(view, papers),
        parse_mode=ParseMode.HTML,
        reply_markup=public_keyboard(view, staff=user.is_staff, openalex=s.openalex is not None),
        disable_web_page_preview=True,
    )
    return True


@guarded
async def public_cb(update: Update, context: Ctx, user):
    pid = int(update.callback_query.data.split(":")[1])
    if not await send_public_page(update, context, user, pid):
        await update.callback_query.answer("That entry is not available.")
        return
    await update.callback_query.answer()


@guarded
async def track_cb(update: Update, context: Ctx, user):
    s = svc(context)
    _, pid, track = update.callback_query.data.split(":")
    result = await s.repo.track(user.id, int(pid), track)
    if result is None:
        await update.callback_query.answer("That entry is not available.")
        return
    tid, created = result
    prof = await s.repo.get_tracking(user.id, tid, user.scoring_weights)
    await update.callback_query.answer("Added to your list" if created else "You already track this one")
    await reply(
        update,
        card(prof, s.today_for(user)),
        parse_mode=ParseMode.HTML,
        reply_markup=card_keyboard(prof),
        disable_web_page_preview=True,
    )


# --------------------------------------------------- suggest a correction / report
@guard()
async def start_edit(update: Update, context: Ctx, user):
    pid = int(update.callback_query.data.split(":")[1])
    context.user_data["edit"] = {"pid": pid}
    codes = list(V.EDITABLE)
    rows = [
        [Btn(V.EDITABLE[c][0], callback_data=cb("ef", c)) for c in codes[i : i + 2]]
        for i in range(0, len(codes), 2)
    ]
    await update.callback_query.answer()
    await reply(update, "What should be corrected? (/cancel to stop)", reply_markup=Markup(rows))
    return PICK


@guard()
async def pick_field(update: Update, context: Ctx, user):
    code = update.callback_query.data.split(":")[1]
    if code not in V.EDITABLE or "edit" not in context.user_data:
        await update.callback_query.answer("Start again with the Suggest a correction button.")
        return ConversationHandler.END
    context.user_data["edit"]["code"] = code
    await update.callback_query.answer()
    hint = " Send - to clear it." if code not in {"email"} else " Send - to remove it."
    await update.callback_query.edit_message_text(f"Send the correct value for {V.EDITABLE[code][0]}.{hint}")
    return VALUE


@guard()
async def got_value(update: Update, context: Ctx, user):
    edit = context.user_data.get("edit") or {}
    code = edit.get("code")
    if not code:
        return ConversationHandler.END
    raw = (update.effective_message.text or "").strip()
    _, _, validator, needs_source = V.EDITABLE[code]
    try:
        value = "" if raw == "-" else validator(raw)
    except ValueError as exc:
        await reply(update, f"{exc} Try again or /cancel.")
        return VALUE
    edit["value"] = "" if value is None else str(value)
    if needs_source and edit["value"]:
        await reply(
            update, "Which web page shows this? A source is required for emails and metrics. Send the link."
        )
        return SOURCE
    return await _submit_edit(update, context, user, None)


@guard()
async def got_source(update: Update, context: Ctx, user):
    try:
        link = V.url(update.effective_message.text)
    except ValueError as exc:
        await reply(update, f"{exc} Send a link, or /cancel.")
        return SOURCE
    return await _submit_edit(update, context, user, link)


async def _submit_edit(update: Update, context: Ctx, user, source: str | None):
    s = svc(context)
    edit = context.user_data.pop("edit", {})
    cfg = s.config
    blocked = await s.repo.submission_block(user, cfg.submission_daily_limit, cfg.max_pending_per_user)
    if blocked:
        await reply(update, blocked)
        return ConversationHandler.END
    cid = await s.repo.create_change_request(user.id, edit["pid"], edit["code"], edit["value"], source, None)
    if cid is None:
        await reply(update, "That entry is not available any more.")
        return ConversationHandler.END
    await reply(update, "Thank you. A moderator will review your suggestion.")
    await announce_submission(context, "correction")
    return ConversationHandler.END


@guard()
async def start_report(update: Update, context: Ctx, user):
    context.user_data["edit"] = {"pid": int(update.callback_query.data.split(":")[1])}
    await update.callback_query.answer()
    await reply(update, "What is wrong with this entry? Describe it in a sentence or two. (/cancel to stop)")
    return REASON


@guard()
async def got_reason(update: Update, context: Ctx, user):
    reason = V.text(update.effective_message.text, 500)
    if len(reason) < 5:
        await reply(update, "Please say a little more, or /cancel.")
        return REASON
    s = svc(context)
    edit = context.user_data.pop("edit", {})
    cfg = s.config
    blocked = await s.repo.submission_block(user, cfg.submission_daily_limit, cfg.max_pending_per_user)
    if blocked:
        await reply(update, blocked)
        return ConversationHandler.END
    cid = await s.repo.create_change_request(user.id, edit["pid"], None, None, None, reason)
    await reply(
        update, "Thank you. A moderator will look at it." if cid else "That entry is not available any more."
    )
    if cid:
        await announce_submission(context, "report")
    return ConversationHandler.END


async def cancel(update: Update, context: Ctx):
    context.user_data.pop("edit", None)
    await update.effective_message.reply_text("Cancelled.")
    return ConversationHandler.END


def handler() -> ConversationHandler:
    text = filters.TEXT & ~filters.COMMAND
    return ConversationHandler(
        entry_points=[
            CallbackQueryHandler(start_edit, pattern=r"^e:\d+$"),
            CallbackQueryHandler(start_report, pattern=r"^rp:\d+$"),
        ],
        states={
            PICK: [CallbackQueryHandler(pick_field, pattern=r"^ef:[a-z0-9]+$")],
            VALUE: [MessageHandler(text, got_value)],
            SOURCE: [MessageHandler(text, got_source)],
            REASON: [MessageHandler(text, got_reason)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        conversation_timeout=900,
        allow_reentry=True,
    )
