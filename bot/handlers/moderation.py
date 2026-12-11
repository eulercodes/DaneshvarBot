"""Moderator review queue and admin account management."""

from __future__ import annotations

import logging

from telegram import InlineKeyboardButton as Btn
from telegram import InlineKeyboardMarkup as Markup
from telegram import Update
from telegram.constants import ParseMode

from ..formatting import e
from ..keyboards import cb
from ..repo import QueueItem, Reviewed
from ..validation import EDITABLE
from .common import Ctx, guard, reply, svc, tell

log = logging.getLogger(__name__)

REASONS = {
    "dup": "It duplicates an existing entry",
    "wrong": "The information looks incorrect",
    "scope": "It is outside the scope of this catalog",
    "spam": "It looks like spam",
    "other": "It did not meet the review guidelines",
}


async def announce_submission(context: Ctx, what: str) -> None:
    """Ping the moderator chat (if configured) that something is waiting."""
    chat = svc(context).config.mod_chat_id
    if chat:
        await tell(context.bot, chat, f"New {what} waiting for review. Moderators: /queue")


def _link(label: str, url: str | None) -> str:
    return f'<a href="{e(url)}">{label}</a>' if url and url.startswith(("http://", "https://")) else ""


def render_item(item: QueueItem, remaining: int) -> str:
    d = item.data
    who = (
        f"@{d['submitter_name']}"
        if d.get("submitter_name")
        else (str(d["submitter"]) if d.get("submitter") else "deleted user")
    )
    head = f"<b>Review queue</b> ({remaining} waiting)\n\n"
    if item.kind == "p":
        lines = [
            f"<b>New professor</b> #{item.id}",
            f"<b>{e(d['name'])}</b> {e(d.get('title') or '')}".strip(),
        ]
        flag = (
            " (NEW, also pending)"
            if d["university_status"] == "pending"
            else f" ({d['colleagues']} already listed)"
        )
        lines.append(f"{e(d['university'])}, {e(d['country'] or '?')}{flag}")
        meta = [m for m in (d.get("eng_field"), d.get("research_area"), d.get("department")) if m]
        if meta:
            lines.append(e(" · ".join(meta)))
        if d.get("keywords"):
            lines.append(f"Keywords: {e(d['keywords'])}")
        if d.get("email"):
            lines.append(f"Email: {e(d['email'])}")
            lines.append(
                "Source: " + (_link("page", d.get("email_source_url")) or "none given (will stay unverified)")
            )
        links = " ".join(
            x
            for x in (
                _link("profile", d.get("profile_url")),
                _link("lab", d.get("lab_url")),
                _link("scholar", d.get("scholar_url")),
            )
            if x
        )
        if links:
            lines.append(links)
        lines.append(f"Submitted by {e(who)}")
        return head + "\n".join(lines)
    if item.kind == "u":
        return (
            head
            + f"<b>New university</b> #{item.id}\n<b>{e(d['name'])}</b>, {e(d['country'] or '?')}\nSubmitted by {e(who)}"
        )
    if d["field"] is None:
        return (
            head + f"<b>Report</b> #{item.id}\n{e(d['professor'])}, {e(d['university'])}\n"
            f"Reason: {e(d.get('reason') or '(none)')}\nSubmitted by {e(who)}"
        )
    label = EDITABLE[d["field"]][0]
    return (
        head + f"<b>Edit suggestion</b> #{item.id}\n{e(d['professor'])}, {e(d['university'])}\n"
        f"{e(label)}: {e(d.get('old_value') or '(empty)')} → <b>{e(d.get('new_value') or '(empty)')}</b>\n"
        + (f"Source: {_link('page', d.get('source_url'))}\n" if d.get("source_url") else "")
        + f"Submitted by {e(who)}"
    )


def item_keyboard(item: QueueItem) -> Markup:
    k, i = item.kind, item.id
    if k == "c" and item.data["field"] is None:
        return Markup(
            [
                [
                    Btn("Resolved", callback_data=cb("q", k, i, "ok")),
                    Btn("Hide professor", callback_data=cb("q", k, i, "hide")),
                ],
                [Btn("Dismiss", callback_data=cb("q", k, i, "no"))],
            ]
        )
    rows = [[Btn("Approve", callback_data=cb("q", k, i, "ok"))]]
    if k == "p" and item.data.get("email"):
        rows[0].append(Btn("Approve without email", callback_data=cb("q", k, i, "okx")))
    rows[0].append(Btn("Reject", callback_data=cb("q", k, i, "no")))
    return Markup(rows)


SHORT = {
    "dup": "Duplicate",
    "wrong": "Incorrect info",
    "scope": "Out of scope",
    "spam": "Spam",
    "other": "Other",
}


def reason_keyboard(kind: str, item_id: int) -> Markup:
    rows = [[Btn(label, callback_data=cb("qr", kind, item_id, code))] for code, label in SHORT.items()]
    rows.append([Btn("< Back", callback_data=cb("qb", kind, item_id))])
    return Markup(rows)


async def _show(update: Update, context: Ctx, item: QueueItem | None, *, edit: bool, note: str = ""):
    s = svc(context)
    if item is None:
        text = (note + "\n\n" if note else "") + "The review queue is empty."
        if edit:
            await update.callback_query.edit_message_text(text)
        else:
            await reply(update, text)
        return
    remaining = await s.repo.queue_count()
    text = (note + "\n\n" if note else "") + render_item(item, remaining)
    kwargs = dict(parse_mode=ParseMode.HTML, reply_markup=item_keyboard(item), disable_web_page_preview=True)
    if edit:
        await update.callback_query.edit_message_text(text, **kwargs)
    else:
        await reply(update, text, **kwargs)


@guard(staff=True)
async def queue_cmd(update: Update, context: Ctx, user):
    await _show(update, context, await svc(context).repo.next_queue_item(), edit=False)


async def _notify_submitter(context: Ctx, r: Reviewed, approved: bool, note: str = "") -> None:
    if r.submitter_chat is None:
        return
    if approved:
        text = f"Good news: {r.label} was approved and is now in the shared catalog. Thank you."
        if r.note:
            text = f"Note on {r.label}: {r.note}"
    else:
        reason = REASONS.get(note, note) if note else "It did not meet the review guidelines"
        text = f"Sorry: {r.label} was not accepted. {reason}."
        if r.kind == "p":
            text += " Anything you tracked privately stays in your list."
    await tell(context.bot, r.submitter_chat, text)


@guard(staff=True)
async def queue_cb(update: Update, context: Ctx, user):
    s = svc(context)
    q = update.callback_query
    parts = q.data.split(":")
    action = parts[0]
    kind, item_id = parts[1], int(parts[2])
    if action == "qb":  # back from the reason picker
        item = await s.repo.queue_item(kind, item_id)
        await q.answer()
        await _show(update, context, item, edit=True)
        return
    if action == "q" and parts[3] == "no":
        await q.answer()
        await q.edit_message_reply_markup(reason_keyboard(kind, item_id))
        return
    result: Reviewed | None
    if action == "qr":
        code = parts[3]
        result = await s.repo.reject(kind, item_id, user.id, code)
        verdict = "Rejected"
        if result:
            await _notify_submitter(context, result, False, code)
    else:
        act = parts[3]
        if act == "hide":
            item = await s.repo.queue_item("c", item_id)
            if item:
                await s.repo.hide_professor(user.id, item.data["entity_id"], "hidden after report")
            result = await s.repo.approve("c", item_id, user.id)
            verdict = "Professor hidden"
        else:
            result = await s.repo.approve(kind, item_id, user.id, drop_email=(act == "okx"))
            verdict = "Approved"
            if result and kind != "c" or result and kind == "c":
                await _notify_submitter(context, result, True)
    if result is None:
        verdict = "Already handled by someone else"
    await q.answer(verdict)
    await _show(update, context, await s.repo.next_queue_item(), edit=True, note=f"{verdict}.")


# ------------------------------------------------------------------ admin
async def _target(update: Update, context: Ctx):
    if not context.args:
        await reply(update, "Give a Telegram id or @username.")
        return None
    target = await svc(context).repo.find_user(context.args[0])
    if target is None:
        await reply(update, "I do not know that user. They must have started the bot.")
    return target


@guard(admin=True)
async def promote(update: Update, context: Ctx, user):
    t = await _target(update, context)
    if t and await svc(context).repo.set_role(user.id, t.id, "moderator"):
        await tell(context.bot, t.chat_id, "You are now a moderator. Use /queue to review submissions.")
        await reply(update, f"{t.id} is now a moderator.")
    elif t:
        await reply(update, "Could not change that user's role.")


@guard(admin=True)
async def demote(update: Update, context: Ctx, user):
    t = await _target(update, context)
    if t and await svc(context).repo.set_role(user.id, t.id, "user"):
        await reply(update, f"{t.id} is now a regular user.")
    elif t:
        await reply(update, "Could not change that user's role.")


@guard(admin=True)
async def ban(update: Update, context: Ctx, user):
    t = await _target(update, context)
    reason = " ".join(context.args[1:])[:200]
    if t and await svc(context).repo.set_banned(user.id, t.id, True, reason):
        await reply(update, f"{t.id} is suspended. Their private data is untouched.")
    elif t:
        await reply(update, "Could not suspend that user.")


@guard(admin=True)
async def unban(update: Update, context: Ctx, user):
    t = await _target(update, context)
    if t and await svc(context).repo.set_banned(user.id, t.id, False):
        await reply(update, f"{t.id} is active again.")


@guard(admin=True)
async def staff_cmd(update: Update, context: Ctx, user):
    rows = await svc(context).repo.staff()
    await reply(update, "\n".join(f"{u.role}: {u.id} @{u.username or '-'}" for u in rows) or "No staff.")


@guard(admin=True)
async def adminstats_cmd(update: Update, context: Ctx, user):
    st = await svc(context).repo.stats()
    await reply(update, "\n".join(f"{k}: {v}" for k, v in st.items()))
