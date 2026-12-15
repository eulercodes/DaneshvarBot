"""/start (sign-up), consent, help, privacy, settings and account deletion."""

from __future__ import annotations

from telegram import InlineKeyboardButton as Btn
from telegram import InlineKeyboardMarkup as Markup
from telegram import Update
from telegram.constants import ParseMode

from .. import actions, checklist, menu, scoring
from ..formatting import card
from ..keyboards import card_keyboard
from ..scheduler import schedule_user
from ..services import valid_timezone
from .common import Ctx, guard, reply, svc

HELP = (
    "<b>Daneshvar</b> helps you track professors, outreach and deadlines for grad applications. "
    "Your notes, statuses and reminders are private to you. Professors and universities live in a "
    "shared catalog that everyone benefits from.\n\n"
    "<b>Daily use</b>\n"
    "/find &lt;text&gt; - search the catalog (name, university, country, topic)\n"
    "/add - add a professor the catalog does not have yet\n"
    "/programs - search degree programs and their deadlines\n"
    "/addprogram - add a program for everyone (after review)\n"
    "/list - your professors by status\n"
    "/today - what needs attention now\n"
    "/top - your best matches by score\n"
    "/deadlines - upcoming deadlines\n"
    "/stats - your pipeline overview\n"
    "/calendar - deadlines and reminders as a calendar file\n"
    "/catalog - numbers about the shared catalog\n"
    "/checklist - getting-started steps\n"
    "/menu - show the menu buttons\n\n"
    "<b>Your data</b>\n"
    "/export - download everything as xlsx\n"
    "/import - bring in a Daneshvar sheet (xlsx or csv)\n"
    "/weights - tune how scores are calculated\n"
    "/digest - daily digest on/off or time (e.g. /digest 08:30)\n"
    "/timezone - e.g. /timezone Asia/Tehran\n"
    "/delete_account - erase all your private data\n"
    "/privacy - what is stored and who sees it"
)

CONSENT = (
    "<b>Welcome to Daneshvar</b>\n\n"
    "Before you start, three things:\n"
    "1. <b>Private:</b> your statuses, notes, scores, reminders and deadlines are visible only to you.\n"
    "2. <b>Shared catalog:</b> universities and professors you add are reviewed by moderators and then "
    "visible to everyone. Add only public information, with a source for emails. Your Telegram id is "
    "never shown to other users.\n"
    "3. <b>Your choice:</b> /export downloads your data and /delete_account erases it.\n\n"
    "Details: /privacy"
)

PRIVACY = (
    "<b>Private (only you)</b>\n"
    "Your tracking of each professor: selection, priority, scores, contact and reply dates, reminders, "
    "notes, deadlines, application status, settings. Moderators and admins do not browse this data.\n\n"
    "<b>Public (everyone, after review)</b>\n"
    "Universities and professors: names, department, research area, public profile links, metrics and "
    "funding facts, and emails that a moderator verified against a source page. Submitters are not "
    "shown to other users.\n\n"
    "<b>What the bot stores about you</b>\n"
    "Telegram user id, chat id, username (so admins can find accounts), timezone, digest settings, and "
    "your private tracking data. Nothing is sold or shared.\n\n"
    "<b>Deleting</b>\n"
    "/delete_account removes your account and all private data. Catalog entries you submitted stay, "
    "anonymised, so others keep benefiting."
)


@guard(consent=False)
async def start(update: Update, context: Ctx, user):
    s = svc(context)
    tg = update.effective_user
    if user is None and s.config.max_users and await s.repo.count_users() >= s.config.max_users:
        await reply(update, "This bot has reached its user limit. Please try again later.")
        return
    cfg = s.config
    user = await s.repo.upsert_user(
        tg.id,
        update.effective_chat.id,
        tg.username,
        cfg.default_timezone,
        cfg.default_digest_time.hour,
        cfg.default_digest_time.minute,
    )
    if user.banned:
        await reply(update, "Your account is suspended.")
        return
    if not user.consented:
        kb = Markup([[Btn("I agree, continue", callback_data="consent:yes")]])
        await reply(update, CONSENT, parse_mode=ParseMode.HTML, reply_markup=kb)
        return
    await reply(update, HELP, parse_mode=ParseMode.HTML, reply_markup=menu.keyboard())
    await show_checklist(update, context, user, only_if_incomplete=True)


@guard(consent=False)
async def consent_cb(update: Update, context: Ctx, user):
    s = svc(context)
    if user is None:
        await update.callback_query.answer("Send /start first")
        return
    await s.repo.update_user(user.id, consented_at=True)
    user = await s.repo.get_user(user.id)
    schedule_user(context.application.job_queue, s, user)
    await update.callback_query.answer("Welcome")
    await update.callback_query.edit_message_reply_markup(None)
    await reply(
        update,
        HELP + "\n\nIf you already keep a Daneshvar sheet, use /import.",
        parse_mode=ParseMode.HTML,
        reply_markup=menu.keyboard(),
    )
    await show_checklist(update, context, user)


async def show_checklist(update: Update, context: Ctx, user, only_if_incomplete: bool = False) -> None:
    s = svc(context)
    profs = await s.repo.list_trackings(user.id, user.scoring_weights)
    items = checklist.steps(user.timezone, s.config.default_timezone, profs)
    if only_if_incomplete and checklist.complete(items):
        return
    await reply(update, checklist.render(items), parse_mode=ParseMode.HTML)


@guard()
async def checklist_cmd(update: Update, context: Ctx, user):
    await show_checklist(update, context, user)


@guard(consent=False)
async def help_cmd(update: Update, context: Ctx, user):
    await reply(update, HELP, parse_mode=ParseMode.HTML)


@guard(consent=False)
async def privacy(update: Update, context: Ctx, user):
    await reply(update, PRIVACY, parse_mode=ParseMode.HTML)


@guard()
async def on_text(update: Update, context: Ctx, user):
    """Free text: a note being dictated, otherwise a gentle hint."""
    s = svc(context)
    text = (update.effective_message.text or "").strip()
    if context.user_data.pop("awaiting_find", False):
        from .browse import run_find

        await run_find(update, context, user, text[:100])
        return
    tid = context.user_data.get("note_for")
    if tid:
        prof = await s.repo.get_tracking(user.id, tid, user.scoring_weights)
        context.user_data.pop("note_for", None)
        if prof is None:
            await reply(update, "That professor is no longer in your list.")
            return
        today = s.today_for(user)
        await s.repo.update_tracking(user.id, tid, actions.add_note(prof, today, text[:1000]))
        prof = await s.repo.get_tracking(user.id, tid, user.scoring_weights)
        await reply(
            update,
            "Note saved.\n\n" + card(prof, today),
            parse_mode=ParseMode.HTML,
            reply_markup=card_keyboard(prof),
            disable_web_page_preview=True,
        )
        return
    await reply(update, "I did not understand that. Tap Find, or send /find <text> to search, or /help.")


@guard()
async def timezone_cmd(update: Update, context: Ctx, user):
    s = svc(context)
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
    await s.repo.update_user(user.id, timezone=name)
    schedule_user(context.application.job_queue, s, await s.repo.get_user(user.id))
    await reply(update, f"Timezone set to {name}.")


@guard()
async def digest_cmd(update: Update, context: Ctx, user):
    s = svc(context)
    arg = context.args[0].lower() if context.args else ""
    if arg in {"on", "off"}:
        await s.repo.update_user(user.id, digest_enabled=(arg == "on"))
    elif ":" in arg:
        try:
            hh, mm = (int(x) for x in arg.split(":"))
            if not (0 <= hh < 24 and 0 <= mm < 60):
                raise ValueError
        except ValueError:
            await reply(update, "Use 24 hour time like /digest 08:30.")
            return
        await s.repo.update_user(user.id, digest_hour=hh, digest_minute=mm, digest_enabled=True)
    elif arg:
        await reply(update, "Use /digest on, /digest off or /digest 08:30.")
        return
    user = await s.repo.get_user(user.id)
    schedule_user(context.application.job_queue, s, user)
    state = "on" if user.digest_enabled else "off"
    await reply(
        update,
        f"Daily digest is {state}, sent at {user.digest_hour:02d}:{user.digest_minute:02d} ({user.timezone}). "
        "It is only sent when there is something to act on.",
    )


@guard()
async def weights_cmd(update: Update, context: Ctx, user):
    """/weights shows the scoring weights; /weights 30 20 20 15 15 or /weights reset changes them."""
    s = svc(context)
    keys = list(scoring.DEFAULT_WEIGHTS)
    if context.args and context.args[0].lower() == "reset":
        await s.repo.update_user(user.id, weights=None)
        user = await s.repo.get_user(user.id)
    elif context.args:
        try:
            nums = [float(x) for x in context.args]
            if len(nums) != len(keys) or any(n < 0 for n in nums) or sum(nums) <= 0:
                raise ValueError
        except ValueError:
            await reply(
                update,
                f"Send {len(keys)} non-negative numbers in this order: "
                + ", ".join(scoring.WEIGHT_LABELS[k] for k in keys)
                + ". Example: /weights 30 20 20 15 15",
            )
            return
        total = sum(nums)
        await s.repo.update_user(
            user.id, weights={k: round(n / total, 4) for k, n in zip(keys, nums, strict=True)}
        )
        user = await s.repo.get_user(user.id)
    w = user.scoring_weights
    lines = [f"{scoring.WEIGHT_LABELS[k]}: {getattr(w, k) * 100:.0f}%" for k in keys]
    await reply(
        update,
        "<b>Score weights</b>\n"
        + "\n".join(lines)
        + "\n\nChange: /weights 30 20 20 15 15  (order as above), "
        "or /weights reset. Blank optional parts never lower a score.",
        parse_mode=ParseMode.HTML,
    )


@guard()
async def me_cmd(update: Update, context: Ctx, user):
    s = svc(context)
    n = len(await s.repo.list_trackings(user.id, user.scoring_weights))
    await reply(update, f"Role: {user.role}\nProfessors you track: {n}\nTimezone: {user.timezone}")


@guard()
async def delete_account(update: Update, context: Ctx, user):
    kb = Markup(
        [[Btn("Yes, erase everything", callback_data="dc:yes"), Btn("Cancel", callback_data="dc:no")]]
    )
    await reply(
        update,
        "This permanently deletes your account and all your private data (statuses, notes, reminders). "
        "Catalog entries you submitted stay, anonymised. Consider /export first. Continue?",
        reply_markup=kb,
    )


@guard()
async def delete_cb(update: Update, context: Ctx, user):
    q = update.callback_query
    s = svc(context)
    if q.data == "dc:yes":
        await s.repo.delete_user(user.id)
        for job in context.application.job_queue.get_jobs_by_name(f"digest:{user.id}"):
            job.schedule_removal()
        await q.answer("Deleted")
        await q.edit_message_text("Done. Your account and private data were deleted. /start to begin again.")
    else:
        await q.answer("Cancelled")
        await q.edit_message_text("Cancelled.")
