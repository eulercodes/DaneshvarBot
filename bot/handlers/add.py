"""/add conversation: capture a new professor in a few steps."""

from __future__ import annotations

import re
import warnings

from telegram import InlineKeyboardButton as Btn
from telegram import InlineKeyboardMarkup as Markup
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ConversationHandler,
    MessageHandler,
    filters,
)

from .. import schema as S
from ..formatting import card
from ..keyboards import card_keyboard
from ..sheets import safe_cell
from .common import Ctx, connected, guarded, reply

TRACK, NAME, UNI, COUNTRY, FIELD, EMAIL, AREA = range(7)
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
FIELD_CODES = {"ce": "CE", "ee": "EE", "both": "CE / EE", "other": "Other"}
SKIP_HINT = "Send /skip to leave it blank."


@guarded
async def start_add(update: Update, context: Ctx):
    if await connected(update, context) is None:
        return ConversationHandler.END
    context.user_data["add"] = {}
    kb = Markup([[Btn("Master's", callback_data="addt:M"), Btn("Doctorate", callback_data="addt:D")]])
    await reply(update, "Which track is this professor for? (/cancel to stop)", reply_markup=kb)
    return TRACK


@guarded
async def got_track(update: Update, context: Ctx):
    q = update.callback_query
    context.user_data["add"]["track"] = q.data.split(":")[1]
    await q.answer()
    await q.edit_message_text("Professor's full name?")
    return NAME


def _text(update: Update, limit: int = 160) -> str:
    return safe_cell((update.effective_message.text or "").strip()[:limit])


@guarded
async def got_name(update: Update, context: Ctx):
    name = _text(update, 120)
    if len(name) < 2:
        await reply(update, "Please send the professor's name.")
        return NAME
    context.user_data["add"]["name"] = name
    await reply(update, "University?")
    return UNI


@guarded
async def got_uni(update: Update, context: Ctx):
    uni = _text(update)
    if not uni:
        await reply(update, "Please send the university name.")
        return UNI
    context.user_data["add"]["university"] = uni
    await reply(update, "Country?")
    return COUNTRY


@guarded
async def got_country(update: Update, context: Ctx):
    context.user_data["add"]["country"] = _text(update, 80)
    kb = Markup([[Btn(v, callback_data=f"addf:{k}") for k, v in FIELD_CODES.items()]])
    await reply(update, "Engineering field?", reply_markup=kb)
    return FIELD


@guarded
async def got_field(update: Update, context: Ctx):
    q = update.callback_query
    context.user_data["add"]["field"] = FIELD_CODES[q.data.split(":")[1]]
    await q.answer()
    await q.edit_message_text("Their email? " + SKIP_HINT)
    return EMAIL


@guarded
async def got_email(update: Update, context: Ctx):
    text = (update.effective_message.text or "").strip()
    if not EMAIL_RE.match(text):
        await reply(update, "That does not look like an email address. Try again or send /skip.")
        return EMAIL
    context.user_data["add"]["email"] = text.lower()
    await reply(update, "Main research area, e.g. Embedded Systems? " + SKIP_HINT)
    return AREA


@guarded
async def skip_email(update: Update, context: Ctx):
    await reply(update, "Main research area, e.g. Embedded Systems? " + SKIP_HINT)
    return AREA


@guarded
async def got_area(update: Update, context: Ctx):
    context.user_data["add"]["area"] = _text(update, 120)
    return await _finish(update, context)


@guarded
async def skip_area(update: Update, context: Ctx):
    return await _finish(update, context)


async def _finish(update: Update, context: Ctx):
    got = await connected(update, context)
    if got is None:
        return ConversationHandler.END
    s, user, tracker = got
    d = context.user_data.pop("add", {})
    track = d.get("track", "M")
    field = d.get("field", "")
    fields = {
        S.COL_NAME: d.get("name", ""),
        S.COL_UNIVERSITY: d.get("university", ""),
        S.COL_COUNTRY: d.get("country", ""),
        S.COL_FIELD: field,
        "Suggested CE/EE Classification": field,
        S.COL_EMAIL: d.get("email", ""),
        S.COL_AREA: d.get("area", ""),
        S.COL_DEGREE: "PhD" if track == "D" else "Master's",
        S.COL_SELECTED: "Not Reviewed",
        S.COL_PRIORITY: "Not Reviewed",
        S.COL_CONTACTED: "No",
        S.COL_RESPONSE_RECEIVED: "Unknown",
        S.COL_RESPONSE_STATUS: "No Contact",
        S.COL_APP_STATUS: "Researching",
    }
    today = s.today_for(user)
    prof = await s.run(tracker.add, track, fields, today)
    prof = await s.run(tracker.get, track, prof.row, None)
    await reply(
        update,
        "Added.\n\n" + card(prof, today),
        parse_mode=ParseMode.HTML,
        reply_markup=card_keyboard(prof),
        disable_web_page_preview=True,
    )
    return ConversationHandler.END


async def cancel(update: Update, context: Ctx):
    context.user_data.pop("add", None)
    await update.effective_message.reply_text("Cancelled.")
    return ConversationHandler.END


def handler() -> ConversationHandler:
    text = filters.TEXT & ~filters.COMMAND
    # Buttons inside /add are tracked per user and chat, which is what we want.
    warnings.filterwarnings("ignore", message=".*per_message=False.*")
    return ConversationHandler(
        entry_points=[CommandHandler("add", start_add)],
        states={
            TRACK: [CallbackQueryHandler(got_track, pattern=r"^addt:[MD]$")],
            NAME: [MessageHandler(text, got_name)],
            UNI: [MessageHandler(text, got_uni)],
            COUNTRY: [MessageHandler(text, got_country)],
            FIELD: [CallbackQueryHandler(got_field, pattern=r"^addf:(ce|ee|both|other)$")],
            EMAIL: [MessageHandler(text, got_email), CommandHandler("skip", skip_email)],
            AREA: [MessageHandler(text, got_area), CommandHandler("skip", skip_area)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        conversation_timeout=900,
        allow_reentry=True,
    )
