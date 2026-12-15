"""/add conversation: add a professor to the shared catalog (after review) and track it.

It can start from /add, or from /fetch when details were read off a faculty page. Anything
already known from the page is not asked again.
"""

from __future__ import annotations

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

from .. import validation as V
from ..formatting import card
from ..keyboards import card_keyboard, cb
from .common import Ctx, guard, reply, svc
from .moderation import announce_submission

TRACK, UNI, UNI_PICK, COUNTRY, NAME, SIMILAR, FIELD, AREA, PROFILE, EMAIL, SOURCE = range(11)
FIELD_CODES = {"ce": "CE", "ee": "EE", "both": "CE / EE", "other": "Other"}
SKIP = "Send /skip to leave it blank."


def _d(context: Ctx) -> dict:
    return context.user_data.setdefault("add", {})


def _track_keyboard() -> Markup:
    return Markup([[Btn("Master's", callback_data="addt:M"), Btn("Doctorate", callback_data="addt:D")]])


@guard()
async def start_add(update: Update, context: Ctx, user):
    context.user_data["add"] = {}
    await reply(
        update,
        "Let's add a professor. First, check /find in case they are already in the catalog. "
        "Tip: /fetch <profile link> can prefill the details from their page.\n"
        "Which degree are you tracking them for? (/cancel to stop)",
        reply_markup=_track_keyboard(),
    )
    return TRACK


@guard()
async def start_prefilled(update: Update, context: Ctx, user):
    """Entry from /fetch: seed the conversation with what the page said."""
    guess = context.user_data.get("fetched")
    if guess is None:
        await update.callback_query.answer("Use /fetch <link> first.")
        return ConversationHandler.END
    d: dict = {"name": guess.name or "", "title": guess.title, "profile_url": guess.source_url}
    if guess.research_area:
        d["area"] = guess.research_area
    if guess.keywords:
        d["keywords"] = ", ".join(guess.keywords[:8])
    if guess.scholar_url:
        d["scholar_url"] = guess.scholar_url
    if guess.lab_url:
        d["lab_url"] = guess.lab_url
    if guess.email:
        d["email"], d["email_source_url"] = guess.email, guess.source_url
    context.user_data["add"] = {k: v for k, v in d.items() if v}
    await update.callback_query.answer()
    await reply(
        update,
        "Great. Which degree are you tracking them for? (/cancel to stop)",
        reply_markup=_track_keyboard(),
    )
    return TRACK


@guard()
async def got_track(update: Update, context: Ctx, user):
    q = update.callback_query
    _d(context)["track"] = q.data.split(":")[1]
    await q.answer()
    await q.edit_message_text("Which university? Send its name.")
    return UNI


@guard()
async def got_uni(update: Update, context: Ctx, user):
    name = V.text(update.effective_message.text, 160)
    if len(name) < 2:
        await reply(update, "Please send the university name.")
        return UNI
    d = _d(context)
    d["uni_name"] = name
    matches = await svc(context).repo.search_universities(user.id, name)
    if not matches:
        await reply(update, "I do not have that university yet. Which country is it in?")
        return COUNTRY
    rows = [[Btn(f"{m['name']} ({m['country'] or '?'})", callback_data=cb("addu", m["id"]))] for m in matches]
    rows.append([Btn("None of these, it is a new one", callback_data="addu:new")])
    await reply(update, "Is it one of these?", reply_markup=Markup(rows))
    return UNI_PICK


@guard()
async def pick_uni(update: Update, context: Ctx, user):
    q = update.callback_query
    choice = q.data.split(":")[1]
    await q.answer()
    d = _d(context)
    if choice == "new":
        await q.edit_message_text(f"New university: {d['uni_name']}. Which country is it in?")
        return COUNTRY
    uid = int(choice)
    name = await svc(context).repo.university_name(user.id, uid)
    if name is None:
        await q.edit_message_text("That university is not available. Start again with /add.")
        return ConversationHandler.END
    d["uni_id"], d["uni_name"] = uid, name
    await q.edit_message_text(f"University: {name}.")
    return await _ask_name(update, context, user)


@guard()
async def got_country(update: Update, context: Ctx, user):
    country = V.text(update.effective_message.text, 80)
    if len(country) < 2:
        await reply(update, "Please send the country name.")
        return COUNTRY
    _d(context)["country"] = country
    return await _ask_name(update, context, user)


async def _ask_name(update: Update, context: Ctx, user):
    name = _d(context).get("name")
    if name:  # known from the page
        return await _name_chosen(update, context, user, name)
    await reply(update, "Professor's full name?")
    return NAME


@guard()
async def got_name(update: Update, context: Ctx, user):
    name = V.text(update.effective_message.text, 120)
    if len(name) < 3:
        await reply(update, "Please send the professor's full name.")
        return NAME
    return await _name_chosen(update, context, user, name)


async def _name_chosen(update: Update, context: Ctx, user, name: str):
    d = _d(context)
    d["name"] = name
    uni_id = d.get("uni_id")
    if uni_id is not None:
        similar = await svc(context).repo.search_professors(user.id, name, limit=5, university_id=uni_id)
        if similar:
            rows = [[Btn(f"Track {h['name']}", callback_data=cb("adds", h["id"]))] for h in similar]
            rows.append([Btn("None of these, add as new", callback_data="adds:new")])
            await reply(
                update,
                f"Already in the catalog at that university. Is {name} one of these?",
                reply_markup=Markup(rows),
            )
            return SIMILAR
    return await _ask_field(update)


@guard()
async def pick_similar(update: Update, context: Ctx, user):
    q = update.callback_query
    choice = q.data.split(":")[1]
    await q.answer()
    if choice == "new":
        await q.edit_message_text("Okay, adding a new entry.")
        return await _ask_field(update)
    s = svc(context)
    result = await s.repo.track(user.id, int(choice), _d(context)["track"])
    context.user_data.pop("add", None)
    if result is None:
        await q.edit_message_text("That entry is not available. Start again with /add.")
        return ConversationHandler.END
    prof = await s.repo.get_tracking(user.id, result[0], user.scoring_weights)
    await q.edit_message_text("Added to your list from the catalog.")
    await reply(
        update,
        card(prof, s.today_for(user)),
        parse_mode=ParseMode.HTML,
        reply_markup=card_keyboard(prof),
        disable_web_page_preview=True,
    )
    return ConversationHandler.END


async def _ask_field(update: Update):
    kb = Markup([[Btn(v, callback_data=f"addf:{k}") for k, v in FIELD_CODES.items()]])
    await reply(update, "Engineering field?", reply_markup=kb)
    return FIELD


@guard()
async def got_field(update: Update, context: Ctx, user):
    q = update.callback_query
    _d(context)["field"] = FIELD_CODES[q.data.split(":")[1]]
    await q.answer()
    await q.edit_message_text(f"Field: {_d(context)['field']}.")
    return await _ask_area(update, context, user)


async def _ask_area(update: Update, context: Ctx, user):
    if _d(context).get("area"):
        return await _ask_profile(update, context, user)
    await reply(update, "Main research area, e.g. Embedded Systems? " + SKIP)
    return AREA


@guard()
async def got_area(update: Update, context: Ctx, user):
    _d(context)["area"] = V.text(update.effective_message.text, 120)
    return await _ask_profile(update, context, user)


@guard()
async def skip_area(update: Update, context: Ctx, user):
    return await _ask_profile(update, context, user)


async def _ask_profile(update: Update, context: Ctx, user):
    if _d(context).get("profile_url"):
        return await _ask_email(update, context, user)
    await reply(update, "Link to their official profile page? Moderators use it to check the entry. " + SKIP)
    return PROFILE


@guard()
async def got_profile(update: Update, context: Ctx, user):
    try:
        _d(context)["profile_url"] = V.url(update.effective_message.text)
    except ValueError as exc:
        await reply(update, f"{exc} Send a link or /skip.")
        return PROFILE
    return await _ask_email(update, context, user)


@guard()
async def skip_profile(update: Update, context: Ctx, user):
    return await _ask_email(update, context, user)


async def _ask_email(update: Update, context: Ctx, user):
    if _d(context).get("email"):  # found on the page, with that page as its source
        return await _finish(update, context, user)
    await reply(update, "Their email, if it is listed publicly? " + SKIP)
    return EMAIL


@guard()
async def got_email(update: Update, context: Ctx, user):
    try:
        _d(context)["email"] = V.email(update.effective_message.text)
    except ValueError as exc:
        await reply(update, f"{exc} Try again or /skip.")
        return EMAIL
    await reply(
        update,
        "Which web page shows that email? A source lets moderators verify it so others can see it. "
        "/skip keeps the email visible to you only.",
    )
    return SOURCE


@guard()
async def skip_email(update: Update, context: Ctx, user):
    return await _finish(update, context, user)


@guard()
async def got_source(update: Update, context: Ctx, user):
    try:
        _d(context)["email_source_url"] = V.url(update.effective_message.text)
    except ValueError as exc:
        await reply(update, f"{exc} Send a link or /skip.")
        return SOURCE
    return await _finish(update, context, user)


@guard()
async def skip_source(update: Update, context: Ctx, user):
    return await _finish(update, context, user)


def _clean_url(value: str | None) -> str | None:
    try:
        return V.url(value) or None
    except ValueError:
        return None


async def _finish(update: Update, context: Ctx, user):
    s = svc(context)
    cfg = s.config
    d = context.user_data.pop("add", {})
    blocked = await s.repo.submission_block(user, cfg.submission_daily_limit, cfg.max_pending_per_user)
    if blocked:
        await reply(update, blocked)
        return ConversationHandler.END
    uni_id = d.get("uni_id")
    if uni_id is None:
        uni_id, _ = await s.repo.create_university(user, d["uni_name"], d.get("country", ""))
    try:
        email = V.email(d.get("email")) or None
    except ValueError:
        email = None
    fields = {
        "eng_field": d.get("field"),
        "research_area": V.text(d.get("area"), 120) or None,
        "keywords": V.text(d.get("keywords"), 200) or None,
        "title": V.text(d.get("title"), 60) or None,
        "profile_url": _clean_url(d.get("profile_url")),
        "scholar_url": _clean_url(d.get("scholar_url")),
        "lab_url": _clean_url(d.get("lab_url")),
        "email": email,
        "email_source_url": _clean_url(d.get("email_source_url")) if email else None,
    }
    pid, created = await s.repo.create_professor(user, uni_id, d["name"], fields)
    result = await s.repo.track(user.id, pid, d["track"])
    if result is None:
        await reply(update, "Something changed while you were adding this. Please try /add again.")
        return ConversationHandler.END
    prof = await s.repo.get_tracking(user.id, result[0], user.scoring_weights)
    note = ""
    if created and not user.is_staff:
        note = (
            "Added to your list. It is visible only to you until a moderator approves it, "
            "then it joins the shared catalog.\n\n"
        )
        await announce_submission(context, "professor")
    elif not created:
        note = "That professor was already in the catalog, so I linked it to your list.\n\n"
    await reply(
        update,
        note + card(prof, s.today_for(user)),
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
    warnings.filterwarnings("ignore", message=".*per_message=False.*")
    return ConversationHandler(
        entry_points=[
            CommandHandler("add", start_add),
            MessageHandler(filters.Regex(r"^Add$"), start_add),
            CallbackQueryHandler(start_prefilled, pattern=r"^fa:go$"),
        ],
        states={
            TRACK: [CallbackQueryHandler(got_track, pattern=r"^addt:[MD]$")],
            UNI: [MessageHandler(text, got_uni)],
            UNI_PICK: [CallbackQueryHandler(pick_uni, pattern=r"^addu:(\d+|new)$")],
            COUNTRY: [MessageHandler(text, got_country)],
            NAME: [MessageHandler(text, got_name)],
            SIMILAR: [CallbackQueryHandler(pick_similar, pattern=r"^adds:(\d+|new)$")],
            FIELD: [CallbackQueryHandler(got_field, pattern=r"^addf:(ce|ee|both|other)$")],
            AREA: [MessageHandler(text, got_area), CommandHandler("skip", skip_area)],
            PROFILE: [MessageHandler(text, got_profile), CommandHandler("skip", skip_profile)],
            EMAIL: [MessageHandler(text, got_email), CommandHandler("skip", skip_email)],
            SOURCE: [MessageHandler(text, got_source), CommandHandler("skip", skip_source)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        conversation_timeout=900,
        allow_reentry=True,
    )
