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
from ..validation import editable_for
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
    if item.kind == "g":
        degree = "Doctorate" if d["track"] == "D" else "Master's"
        flag = " (NEW, also pending)" if d["university_status"] == "pending" else ""
        lines = [
            f"<b>New program</b> #{item.id}",
            f"<b>{e(d['name'])}</b>, {degree}" + (f", {e(d['intake'])}" if d.get("intake") else ""),
            f"{e(d['university'])}, {e(d['country'] or '?')}{flag}",
        ]
        if d.get("deadline"):
            lines.append(
                f"Deadline: {d['deadline'].isoformat()}  Source: "
                + (_link("page", d.get("deadline_source_url")) or "none given")
            )
        for label, key in (("Language", "language_test"), ("Requirements", "requirements")):
            if d.get(key):
                lines.append(f"{label}: {e(d[key])}")
        if _link("program page", d.get("url")):
            lines.append(_link("program page", d.get("url")))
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
    label = editable_for(d["entity"])[d["field"]][0]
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
                    Btn("Hide entry", callback_data=cb("q", k, i, "hide")),
                ],
                [Btn("Dismiss", callback_data=cb("q", k, i, "no"))],
            ]
        )
    rows = [[Btn("Approve", callback_data=cb("q", k, i, "ok"))]]
    if k == "p" and item.data.get("email"):
        rows[0].append(Btn("Approve without email", callback_data=cb("q", k, i, "okx")))
    rows[0].append(Btn("Reject", callback_data=cb("q", k, i, "no")))
    if k == "p" and (item.data.get("email_source_url") or item.data.get("profile_url")):
        rows.append([Btn("Check the page", callback_data=cb("qv", i))])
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
            if item and item.data["entity"] == "program":
                await s.repo.hide_program(user.id, item.data["entity_id"], "hidden after report")
            elif item:
                await s.repo.hide_professor(user.id, item.data["entity_id"], "hidden after report")
            result = await s.repo.approve("c", item_id, user.id)
            verdict = "Entry hidden"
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


# ---------------------------------------------------------------- OpenAlex
def _candidate_text(i: int, a, university: str) -> str:
    from ..openalex import affiliation_matches

    where = ", ".join(a.institutions[:2]) or "no affiliation listed"
    match = " (affiliation matches)" if affiliation_matches(a, university) else ""
    h = f"h-index {a.h_index}" if a.h_index is not None else "h-index n/a"
    return (
        f'{i}. <a href="https://openalex.org/{a.id}">{e(a.name)}</a>{match}\n'
        f"   {e(where)}\n   {h}, {a.citations} citations, {a.works} works"
    )


@guard(staff=True)
async def openalex_start(update: Update, context: Ctx, user):
    from ..openalex import OpenAlexError

    s = svc(context)
    if s.openalex is None:
        await update.callback_query.answer("OpenAlex is turned off.")
        return
    pid = int(update.callback_query.data.split(":")[1])
    view = await s.repo.get_catalog_professor(user.id, pid)
    if view is None or view["status"] != "approved":
        await update.callback_query.answer("Only approved entries can be linked.")
        return
    await update.callback_query.answer("Searching OpenAlex...")
    try:
        found = await s.openalex.search_authors(view["name"], view["university"])
    except OpenAlexError as exc:
        await reply(update, str(exc))
        return
    if not found:
        await reply(update, "OpenAlex has no author with that name.")
        return
    body = "\n\n".join(_candidate_text(i, a, view["university"]) for i, a in enumerate(found, 1))
    rows = [[Btn(f"{i}", callback_data=cb("oal", pid, a.id[1:]))] for i, a in enumerate(found, 1)]
    rows.append([Btn("None of these", callback_data=cb("oal", pid, 0))])
    await reply(
        update,
        f"<b>Link {e(view['name'])}, {e(view['university'])}</b>\nOpen each name to check the affiliation and "
        f"papers, then pick the right person.\n\n{body}",
        parse_mode=ParseMode.HTML,
        reply_markup=Markup(rows),
        disable_web_page_preview=True,
    )


@guard(staff=True)
async def openalex_pick(update: Update, context: Ctx, user):
    from .. import enrich
    from ..openalex import OpenAlexError
    from .catalog import send_public_page

    s = svc(context)
    _, pid, num = update.callback_query.data.split(":")
    if num == "0":
        await update.callback_query.answer("Cancelled")
        await update.callback_query.edit_message_reply_markup(None)
        return
    await update.callback_query.answer("Fetching...")
    try:
        author = await enrich.link(s.repo, s.openalex, user.id, int(pid), "A" + num)
    except OpenAlexError as exc:
        await reply(update, str(exc))
        return
    await update.callback_query.edit_message_reply_markup(None)
    await reply(update, f"Linked to {author.name}. Metrics and top papers were updated.")
    await send_public_page(update, context, user, int(pid))


@guard(staff=True)
async def openalex_refresh(update: Update, context: Ctx, user):
    from .. import enrich
    from ..openalex import OpenAlexError
    from .catalog import send_public_page

    s = svc(context)
    pid = int(update.callback_query.data.split(":")[1])
    view = await s.repo.get_catalog_professor(user.id, pid)
    if view is None or not view.get("openalex_id"):
        await update.callback_query.answer("Not linked.")
        return
    await update.callback_query.answer("Refreshing...")
    try:
        await enrich.link(s.repo, s.openalex, user.id, pid, view["openalex_id"])
    except OpenAlexError as exc:
        await reply(update, str(exc))
        return
    await send_public_page(update, context, user, pid)


@guard(staff=True)
async def openalex_unlink(update: Update, context: Ctx, user):
    pid = int(update.callback_query.data.split(":")[1])
    ok = await svc(context).repo.clear_openalex(user.id, pid)
    await update.callback_query.answer("Unlinked" if ok else "Not linked.")


# ------------------------------------------------------- check the source page
@guard(staff=True)
async def check_page_cb(update: Update, context: Ctx, user):
    """Read the submitted page and report whether it mentions the person and their email."""
    from ..pageparse import check_claims, parse_profile
    from .fetch import load_page

    s = svc(context)
    pid = int(update.callback_query.data.split(":")[1])
    item = await s.repo.queue_item("p", pid)
    if item is None:
        await update.callback_query.answer("That item is gone.")
        return
    d = item.data
    link = d.get("email_source_url") or d.get("profile_url")
    if not link:
        await update.callback_query.answer("No link was submitted for this entry.")
        return
    await update.callback_query.answer("Reading the page...")
    page = await load_page(update, context, user, link)
    if page is None:
        return
    claims = check_claims(page.html, d["name"], d.get("email"))
    guess = parse_profile(page.html, page.url)
    mark = lambda ok: "yes" if ok else "NOT found"  # noqa: E731
    lines = [
        f"<b>Page check</b> for {e(d['name'])}",
        f"Opened: {e(page.url)}",
        f"Name on the page: {mark(claims['name'])}",
    ]
    if d.get("email"):
        lines.append(f"Email {e(d['email'])} on the page: {mark(claims.get('email'))}")
    if guess.title:
        lines.append(f"Title on the page: {e(guess.title)}")
    if guess.keywords:
        lines.append(f"Research on the page: {e(', '.join(guess.keywords[:5]))}")
    lines.append("\nThis only reads what the page says. You still decide.")
    await reply(update, "\n".join(lines), parse_mode=ParseMode.HTML, disable_web_page_preview=True)
