"""/start, /help, /connect, /disconnect, /privacy and the free-text dispatcher."""

from __future__ import annotations

from telegram import InlineKeyboardButton as Btn
from telegram import InlineKeyboardMarkup as Markup
from telegram import Update
from telegram.constants import ParseMode

from .. import actions
from ..formatting import card, e
from ..keyboards import card_keyboard
from ..scheduler import schedule_user
from ..services import valid_timezone
from ..sheets import extract_sheet_id
from .common import Ctx, connected, guarded, reply, svc

HELP = (
    "<b>Daneshvar</b> keeps your professor outreach and grad applications in your own "
    "Google Sheet and nudges you when something needs attention.\n\n"
    "<b>Daily use</b>\n"
    "/add - add a professor in a few taps\n"
    "/find &lt;text&gt; - search name, university, country, area\n"
    "/list - browse by status (selected, waiting, reminders, ...)\n"
    "/top - best matches by Overall Score\n"
    "/today - what needs attention now\n"
    "/deadlines - upcoming application deadlines\n"
    "/stats - overview of your pipeline\n\n"
    "<b>Setup</b>\n"
    "/connect - link your Google Sheet\n"
    "/digest - daily digest on/off or time (e.g. /digest 08:30)\n"
    "/timezone - e.g. /timezone Asia/Tehran\n"
    "/disconnect - forget your sheet and settings\n"
    "/privacy - what this bot stores"
)


def connect_text(email: str) -> str:
    return (
        "<b>Connect your sheet</b>\n"
        "1. Get the Daneshvar template (link in the project README) and open it as a "
        "Google Sheet.\n"
        "2. Click Share and add this address as <b>Editor</b>:\n"
        f"<code>{e(email)}</code>\n"
        "3. Send me the sheet link (or /connect &lt;link&gt;).\n\n"
        "The sheet stays yours. I only edit input cells, never your formulas."
    )


@guarded
async def start(update: Update, context: Ctx):
    s = svc(context)
    uid = update.effective_user.id
    user = s.store.get(uid)
    if user is None:
        if s.config.max_users and s.store.count() >= s.config.max_users:
            await reply(update, "This bot has reached its user limit. Please try again later.")
            return
        cfg = s.config
        user = s.store.upsert(
            uid,
            update.effective_chat.id,
            cfg.default_timezone,
            cfg.default_digest_time.hour,
            cfg.default_digest_time.minute,
        )
    await reply(update, HELP, parse_mode=ParseMode.HTML)
    if not user.sheet_id:
        await reply(update, connect_text(s.config.service_account_email), parse_mode=ParseMode.HTML)
        context.user_data["awaiting_sheet"] = True


@guarded
async def help_cmd(update: Update, context: Ctx):
    await reply(update, HELP, parse_mode=ParseMode.HTML)


@guarded
async def connect(update: Update, context: Ctx):
    s = svc(context)
    uid = update.effective_user.id
    if s.store.get(uid) is None:
        await start(update, context)
        return
    if context.args:
        await _do_connect(update, context, " ".join(context.args))
        return
    context.user_data["awaiting_sheet"] = True
    await reply(update, connect_text(s.config.service_account_email), parse_mode=ParseMode.HTML)


async def _do_connect(update: Update, context: Ctx, text: str):
    s = svc(context)
    uid = update.effective_user.id
    sheet_id = extract_sheet_id(text)
    if not sheet_id:
        await reply(
            update, "That does not look like a Google Sheets link. Send the full URL from your browser."
        )
        return
    await reply(update, "Checking your sheet...")
    counts = await s.run(s.connect_sync, uid, sheet_id)
    s.store.set_sheet(uid, sheet_id)
    context.user_data.pop("awaiting_sheet", None)
    user = s.store.get(uid)
    schedule_user(context.application.job_queue, s, user)
    summary = (
        ", ".join(
            f"{n} in {'Master' + chr(39) + 's' if t == 'M' else 'Doctorate'}"
            for t, n in sorted(counts.items())
        )
        or "no professors yet"
    )
    await reply(
        update,
        f"Connected. I found {summary}.\n\nTry /add, /list or /today. "
        f"Your daily digest is on at {user.digest_hour:02d}:{user.digest_minute:02d} "
        f"({user.timezone}); change it with /digest and /timezone.",
    )


@guarded
async def on_text(update: Update, context: Ctx):
    """Free text: a sheet link while connecting, or a note being dictated."""
    text = (update.effective_message.text or "").strip()
    if extract_sheet_id(text) and (context.user_data.get("awaiting_sheet") or "/spreadsheets/d/" in text):
        await _do_connect(update, context, text)
        return
    if context.user_data.get("awaiting_sheet"):
        await reply(
            update, "That does not look like a Google Sheets link. Paste the full URL from your browser."
        )
        return
    note = context.user_data.get("note_for")
    if note:
        track, row, key = note
        got = await connected(update, context)
        if got is None:
            return
        s, user, tracker = got
        today = s.today_for(user)
        prof = await s.run(tracker.get, track, row, key)
        changes = actions.add_note(prof, today, text[:1000])
        await s.run(tracker.update, prof, changes, today)
        context.user_data.pop("note_for", None)
        prof = await s.run(tracker.get, track, row, key)
        await reply(
            update,
            "Note saved.\n\n" + card(prof, today),
            parse_mode=ParseMode.HTML,
            reply_markup=card_keyboard(prof),
            disable_web_page_preview=True,
        )
        return
    await reply(update, "I did not understand that. Send /help to see what I can do.")


@guarded
async def disconnect(update: Update, context: Ctx):
    kb = Markup([[Btn("Yes, forget me", callback_data="dc:yes"), Btn("Cancel", callback_data="dc:no")]])
    await reply(
        update,
        "This removes your sheet link and settings from the bot. Your sheet itself is not touched. Continue?",
        reply_markup=kb,
    )


@guarded
async def disconnect_cb(update: Update, context: Ctx):
    q = update.callback_query
    s = svc(context)
    if q.data == "dc:yes":
        uid = update.effective_user.id
        s.store.delete(uid)
        s.cache.drop(uid)
        for job in context.application.job_queue.get_jobs_by_name(f"digest:{uid}"):
            job.schedule_removal()
        await q.answer("Removed")
        await q.edit_message_text("Done. Your link and settings were deleted. /start to set up again.")
    else:
        await q.answer("Cancelled")
        await q.edit_message_text("Cancelled.")


@guarded
async def privacy(update: Update, context: Ctx):
    await reply(
        update,
        "<b>What is stored</b>\n"
        "Only your Telegram user id, chat id, the id of your sheet, your timezone and digest "
        "time, kept on the bot server.\n\n"
        "<b>What is not stored</b>\n"
        "Professor names, emails, notes and everything else stay in your Google Sheet. The bot "
        "reads them on demand and keeps them in memory for a few seconds.\n\n"
        "Use /disconnect to delete your data from the bot at any time. You can also remove the "
        "bot's access by unsharing the sheet.",
        parse_mode=ParseMode.HTML,
    )


@guarded
async def timezone_cmd(update: Update, context: Ctx):
    s = svc(context)
    user = s.store.get(update.effective_user.id)
    if user is None:
        await reply(update, "Send /start first.")
        return
    if not context.args:
        await reply(
            update,
            f"Your timezone is {user.timezone}. Change it with /timezone Region/City, e.g. /timezone Asia/Tehran.",
        )
        return
    name = context.args[0]
    if not valid_timezone(name):
        await reply(
            update,
            "Unknown timezone. Use an IANA name such as Asia/Tehran, Europe/Berlin or America/New_York.",
        )
        return
    s.store.set_timezone(user.user_id, name)
    schedule_user(context.application.job_queue, s, s.store.get(user.user_id))
    await reply(update, f"Timezone set to {name}.")


@guarded
async def digest_cmd(update: Update, context: Ctx):
    s = svc(context)
    user = s.store.get(update.effective_user.id)
    if user is None:
        await reply(update, "Send /start first.")
        return
    arg = context.args[0].lower() if context.args else ""
    if arg in {"on", "off"}:
        s.store.set_digest_enabled(user.user_id, arg == "on")
    elif ":" in arg:
        try:
            hh, mm = arg.split(":")
            hh, mm = int(hh), int(mm)
            if not (0 <= hh < 24 and 0 <= mm < 60):
                raise ValueError
        except ValueError:
            await reply(update, "Use 24 hour time like /digest 08:30.")
            return
        s.store.set_digest_time(user.user_id, hh, mm)
        s.store.set_digest_enabled(user.user_id, True)
    elif arg:
        await reply(update, "Use /digest on, /digest off or /digest 08:30.")
        return
    user = s.store.get(user.user_id)
    schedule_user(context.application.job_queue, s, user)
    state = "on" if user.digest_enabled else "off"
    await reply(
        update,
        f"Daily digest is {state}, sent at {user.digest_hour:02d}:{user.digest_minute:02d} ({user.timezone}). "
        "It is only sent when there is something to act on.",
    )
