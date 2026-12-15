"""Programs in the shared catalog: search, view, link to a professor, add, and suggest corrections."""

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
from ..formatting import card, program_card
from ..keyboards import card_keyboard, cb, program_hits, program_keyboard
from .common import Ctx, guard, guarded, reply, svc
from .moderation import announce_submission

UNI, UNI_PICK, NAME, TRACK, INTAKE, DEADLINE, SOURCE, URL, LANG, NOTES = range(10)
P_PICK, P_VALUE, P_SOURCE, P_REASON = range(4)
SKIP = "Send /skip to leave it blank."


# ------------------------------------------------------------ search and view
@guarded
async def programs_cmd(update: Update, context: Ctx, user):
    query = " ".join(context.args or []).strip()
    if not query:
        await reply(
            update,
            "Usage: /programs <text>, for example /programs munich electrical or /programs phd 2027.\n"
            "Not there? /addprogram adds it for everyone, after review.",
        )
        return
    found = await svc(context).repo.search_programs(user.id, query, limit=10)
    if not found:
        await reply(update, "No program matches that. /addprogram adds one.")
        return
    await reply(
        update,
        f"<b>{len(found)} program(s)</b>",
        parse_mode=ParseMode.HTML,
        reply_markup=Markup(program_hits(found)),
    )


async def send_program(update: Update, context: Ctx, user, gid: int) -> bool:
    s = svc(context)
    view = await s.repo.get_program(user.id, gid)
    if view is None:
        return False
    await reply(
        update,
        program_card(view, s.today_for(user)),
        parse_mode=ParseMode.HTML,
        reply_markup=program_keyboard(view),
        disable_web_page_preview=True,
    )
    return True


@guarded
async def program_cb(update: Update, context: Ctx, user):
    gid = int(update.callback_query.data.split(":")[1])
    if not await send_program(update, context, user, gid):
        await update.callback_query.answer("That program is not available.")
        return
    await update.callback_query.answer()


@guarded
async def link_cb(update: Update, context: Ctx, user):
    """Attach (or detach) a program to one of your tracked professors."""
    s = svc(context)
    _, tid, gid = update.callback_query.data.split(":")
    ok = await s.repo.link_program(user.id, int(tid), int(gid) or None)
    if not ok:
        await update.callback_query.answer("That program does not fit this professor.")
        return
    prof = await s.repo.get_tracking(user.id, int(tid), user.scoring_weights)
    await update.callback_query.answer("Program linked" if int(gid) else "Program unlinked")
    await update.callback_query.edit_message_text(
        card(prof, s.today_for(user)),
        parse_mode=ParseMode.HTML,
        reply_markup=card_keyboard(prof),
        disable_web_page_preview=True,
    )


# ------------------------------------------------------------- add a program
def _d(context: Ctx) -> dict:
    return context.user_data.setdefault("prog", {})


@guard()
async def start_add(update: Update, context: Ctx, user):
    context.user_data["prog"] = {}
    await reply(update, "Let's add a program. Which university is it at? Send its name. (/cancel to stop)")
    return UNI


@guard()
async def start_from_card(update: Update, context: Ctx, user):
    tid = int(update.callback_query.data.split(":")[1])
    prof = await svc(context).repo.get_tracking(user.id, tid, user.scoring_weights)
    if prof is None:
        await update.callback_query.answer("That professor is not in your list any more.")
        return ConversationHandler.END
    context.user_data["prog"] = {
        "tid": tid,
        "uni_id": prof.uid,
        "uni_name": prof.university,
        "track": prof.track,
    }
    await update.callback_query.answer()
    await reply(
        update,
        f"Adding a program at {prof.university}. What is it called? "
        "For example: MSc Electrical Engineering. (/cancel to stop)",
    )
    return NAME


@guard()
async def got_uni(update: Update, context: Ctx, user):
    name = V.text(update.effective_message.text, 160)
    matches = await svc(context).repo.search_universities(user.id, name)
    if not matches:
        await reply(
            update,
            "That university is not in the catalog yet. Add a professor from it first with /add, "
            "then come back to /addprogram.",
        )
        return ConversationHandler.END
    rows = [[Btn(f"{m['name']} ({m['country'] or '?'})", callback_data=cb("pgu", m["id"]))] for m in matches]
    await reply(update, "Which one?", reply_markup=Markup(rows))
    return UNI_PICK


@guard()
async def pick_uni(update: Update, context: Ctx, user):
    q = update.callback_query
    uid = int(q.data.split(":")[1])
    name = await svc(context).repo.university_name(user.id, uid)
    await q.answer()
    if name is None:
        await q.edit_message_text("That university is not available.")
        return ConversationHandler.END
    _d(context).update(uni_id=uid, uni_name=name)
    await q.edit_message_text(f"University: {name}.")
    await reply(update, "What is the program called? For example: MSc Electrical Engineering")
    return NAME


@guard()
async def got_name(update: Update, context: Ctx, user):
    name = V.text(update.effective_message.text, 160)
    if len(name) < 3:
        await reply(update, "Please send the program name.")
        return NAME
    d = _d(context)
    d["name"] = name
    if d.get("track"):
        return await _ask_intake(update)
    kb = Markup([[Btn("Master's", callback_data="pgt:M"), Btn("Doctorate", callback_data="pgt:D")]])
    await reply(update, "Which degree is it?", reply_markup=kb)
    return TRACK


@guard()
async def got_track(update: Update, context: Ctx, user):
    q = update.callback_query
    _d(context)["track"] = q.data.split(":")[1]
    await q.answer()
    await q.edit_message_text("Degree saved.")
    return await _ask_intake(update)


async def _ask_intake(update: Update):
    await reply(update, "Which intake? For example: Fall 2027. " + SKIP)
    return INTAKE


@guard()
async def got_intake(update: Update, context: Ctx, user):
    _d(context)["intake"] = V.text(update.effective_message.text, 40)
    return await _ask_deadline(update)


@guard()
async def skip_intake(update: Update, context: Ctx, user):
    return await _ask_deadline(update)


async def _ask_deadline(update: Update):
    await reply(update, "Application deadline as YYYY-MM-DD, for example 2027-01-15? " + SKIP)
    return DEADLINE


@guard()
async def got_deadline(update: Update, context: Ctx, user):
    try:
        _d(context)["deadline"] = V.iso_date(update.effective_message.text)
    except ValueError as exc:
        await reply(update, f"{exc} Try again or /skip.")
        return DEADLINE
    await reply(
        update,
        "Which official page states that deadline? A source is required so moderators can check it. "
        "/skip drops the deadline instead.",
    )
    return SOURCE


@guard()
async def skip_deadline(update: Update, context: Ctx, user):
    return await _ask_url(update)


@guard()
async def got_source(update: Update, context: Ctx, user):
    try:
        _d(context)["deadline_source_url"] = V.url(update.effective_message.text)
    except ValueError as exc:
        await reply(update, f"{exc} Send a link, or /skip to drop the deadline.")
        return SOURCE
    return await _ask_url(update)


@guard()
async def skip_source(update: Update, context: Ctx, user):
    d = _d(context)
    d.pop("deadline", None)
    return await _ask_url(update)


async def _ask_url(update: Update):
    await reply(update, "Link to the program's own page? " + SKIP)
    return URL


@guard()
async def got_url(update: Update, context: Ctx, user):
    try:
        _d(context)["url"] = V.url(update.effective_message.text)
    except ValueError as exc:
        await reply(update, f"{exc} Send a link or /skip.")
        return URL
    return await _ask_lang(update)


@guard()
async def skip_url(update: Update, context: Ctx, user):
    return await _ask_lang(update)


async def _ask_lang(update: Update):
    await reply(update, "Language requirement, for example IELTS 6.5 or TOEFL 90? " + SKIP)
    return LANG


@guard()
async def got_lang(update: Update, context: Ctx, user):
    _d(context)["language_test"] = V.text(update.effective_message.text, 120)
    return await _ask_notes(update)


@guard()
async def skip_lang(update: Update, context: Ctx, user):
    return await _ask_notes(update)


async def _ask_notes(update: Update):
    await reply(
        update, "Any other requirements, such as GPA, documents or funding? One short message. " + SKIP
    )
    return NOTES


@guard()
async def got_notes(update: Update, context: Ctx, user):
    _d(context)["requirements"] = V.text(update.effective_message.text, 500)
    return await _finish(update, context, user)


@guard()
async def skip_notes(update: Update, context: Ctx, user):
    return await _finish(update, context, user)


async def _finish(update: Update, context: Ctx, user):
    s = svc(context)
    cfg = s.config
    d = context.user_data.pop("prog", {})
    blocked = await s.repo.submission_block(user, cfg.submission_daily_limit, cfg.max_pending_per_user)
    if blocked:
        await reply(update, blocked)
        return ConversationHandler.END
    fields = {
        k: d.get(k)
        for k in ("intake", "deadline", "deadline_source_url", "url", "language_test", "requirements")
    }
    gid, created = await s.repo.create_program(user, d["uni_id"], d["track"], d["name"], fields)
    note = ""
    if d.get("tid") is not None and await s.repo.link_program(user.id, d["tid"], gid):
        note = "I linked it to your professor. "
    if created and not user.is_staff:
        note += "It is visible only to you until a moderator approves it."
        await announce_submission(context, "program")
    elif not created:
        note += "That program was already in the catalog."
    view = await s.repo.get_program(user.id, gid)
    await reply(
        update,
        (note + "\n\n" if note else "") + program_card(view, s.today_for(user)),
        parse_mode=ParseMode.HTML,
        reply_markup=program_keyboard(view),
        disable_web_page_preview=True,
    )
    return ConversationHandler.END


async def cancel_add(update: Update, context: Ctx):
    context.user_data.pop("prog", None)
    await update.effective_message.reply_text("Cancelled.")
    return ConversationHandler.END


def add_handler() -> ConversationHandler:
    text = filters.TEXT & ~filters.COMMAND
    warnings.filterwarnings("ignore", message=".*per_message=False.*")
    return ConversationHandler(
        entry_points=[
            CommandHandler("addprogram", start_add),
            CallbackQueryHandler(start_from_card, pattern=r"^pa:\d+$"),
        ],
        states={
            UNI: [MessageHandler(text, got_uni)],
            UNI_PICK: [CallbackQueryHandler(pick_uni, pattern=r"^pgu:\d+$")],
            NAME: [MessageHandler(text, got_name)],
            TRACK: [CallbackQueryHandler(got_track, pattern=r"^pgt:[MD]$")],
            INTAKE: [MessageHandler(text, got_intake), CommandHandler("skip", skip_intake)],
            DEADLINE: [MessageHandler(text, got_deadline), CommandHandler("skip", skip_deadline)],
            SOURCE: [MessageHandler(text, got_source), CommandHandler("skip", skip_source)],
            URL: [MessageHandler(text, got_url), CommandHandler("skip", skip_url)],
            LANG: [MessageHandler(text, got_lang), CommandHandler("skip", skip_lang)],
            NOTES: [MessageHandler(text, got_notes), CommandHandler("skip", skip_notes)],
        },
        fallbacks=[CommandHandler("cancel", cancel_add)],
        conversation_timeout=900,
        allow_reentry=True,
    )


# ----------------------------------------------- suggest a correction / report
@guard()
async def start_edit(update: Update, context: Ctx, user):
    gid = int(update.callback_query.data.split(":")[1])
    context.user_data["pedit"] = {"gid": gid}
    codes = list(V.PROGRAM_EDITABLE)
    rows = [
        [Btn(V.PROGRAM_EDITABLE[c][0], callback_data=cb("gf", c)) for c in codes[i : i + 2]]
        for i in range(0, len(codes), 2)
    ]
    await update.callback_query.answer()
    await reply(update, "What should be corrected? (/cancel to stop)", reply_markup=Markup(rows))
    return P_PICK


@guard()
async def pick_field(update: Update, context: Ctx, user):
    code = update.callback_query.data.split(":")[1]
    if code not in V.PROGRAM_EDITABLE or "pedit" not in context.user_data:
        await update.callback_query.answer("Start again from the program page.")
        return ConversationHandler.END
    context.user_data["pedit"]["code"] = code
    await update.callback_query.answer()
    hint = " For a deadline use YYYY-MM-DD." if code == "deadline" else ""
    await update.callback_query.edit_message_text(
        f"Send the correct value for {V.PROGRAM_EDITABLE[code][0]}.{hint} Send - to clear it."
    )
    return P_VALUE


@guard()
async def got_value(update: Update, context: Ctx, user):
    edit = context.user_data.get("pedit") or {}
    code = edit.get("code")
    if not code:
        return ConversationHandler.END
    raw = (update.effective_message.text or "").strip()
    _, _, validator, needs_source = V.PROGRAM_EDITABLE[code]
    try:
        value = "" if raw == "-" else validator(raw)
    except ValueError as exc:
        await reply(update, f"{exc} Try again or /cancel.")
        return P_VALUE
    edit["value"] = "" if value is None else str(value)
    if needs_source and edit["value"]:
        await reply(update, "Which official page shows this? A source is required. Send the link.")
        return P_SOURCE
    return await _submit(update, context, user, None)


@guard()
async def got_source_edit(update: Update, context: Ctx, user):
    try:
        link = V.url(update.effective_message.text)
    except ValueError as exc:
        await reply(update, f"{exc} Send a link, or /cancel.")
        return P_SOURCE
    return await _submit(update, context, user, link)


async def _submit(update: Update, context: Ctx, user, source: str | None):
    s = svc(context)
    edit = context.user_data.pop("pedit", {})
    cfg = s.config
    blocked = await s.repo.submission_block(user, cfg.submission_daily_limit, cfg.max_pending_per_user)
    if blocked:
        await reply(update, blocked)
        return ConversationHandler.END
    cid = await s.repo.create_program_change(user.id, edit["gid"], edit["code"], edit["value"], source, None)
    if cid is None:
        await reply(update, "That program is not available any more.")
        return ConversationHandler.END
    await reply(update, "Thank you. A moderator will review your suggestion.")
    await announce_submission(context, "program correction")
    return ConversationHandler.END


@guard()
async def start_report(update: Update, context: Ctx, user):
    context.user_data["pedit"] = {"gid": int(update.callback_query.data.split(":")[1])}
    await update.callback_query.answer()
    await reply(
        update, "What is wrong with this program? Describe it in a sentence or two. (/cancel to stop)"
    )
    return P_REASON


@guard()
async def got_reason(update: Update, context: Ctx, user):
    reason = V.text(update.effective_message.text, 500)
    if len(reason) < 5:
        await reply(update, "Please say a little more, or /cancel.")
        return P_REASON
    s = svc(context)
    edit = context.user_data.pop("pedit", {})
    cfg = s.config
    blocked = await s.repo.submission_block(user, cfg.submission_daily_limit, cfg.max_pending_per_user)
    if blocked:
        await reply(update, blocked)
        return ConversationHandler.END
    cid = await s.repo.create_program_change(user.id, edit["gid"], None, None, None, reason)
    await reply(
        update,
        "Thank you. A moderator will look at it." if cid else "That program is not available any more.",
    )
    if cid:
        await announce_submission(context, "program report")
    return ConversationHandler.END


async def cancel_edit(update: Update, context: Ctx):
    context.user_data.pop("pedit", None)
    await update.effective_message.reply_text("Cancelled.")
    return ConversationHandler.END


def edit_handler() -> ConversationHandler:
    text = filters.TEXT & ~filters.COMMAND
    return ConversationHandler(
        entry_points=[
            CallbackQueryHandler(start_edit, pattern=r"^ge:\d+$"),
            CallbackQueryHandler(start_report, pattern=r"^gr:\d+$"),
        ],
        states={
            P_PICK: [CallbackQueryHandler(pick_field, pattern=r"^gf:[a-z]+$")],
            P_VALUE: [MessageHandler(text, got_value)],
            P_SOURCE: [MessageHandler(text, got_source_edit)],
            P_REASON: [MessageHandler(text, got_reason)],
        },
        fallbacks=[CommandHandler("cancel", cancel_edit)],
        conversation_timeout=900,
        allow_reentry=True,
    )
