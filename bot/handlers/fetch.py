"""/fetch: read a public faculty page and offer its details as a starting point for /add."""

from __future__ import annotations

import logging
from html import escape

from telegram import InlineKeyboardButton as Btn
from telegram import InlineKeyboardMarkup as Markup
from telegram import Update
from telegram.constants import ParseMode

from .. import validation as V
from ..pagefetch import FetchedPage, FetchError
from ..pageparse import ProfileGuess, parse_profile
from .common import Ctx, guarded, reply, svc

log = logging.getLogger(__name__)


async def load_page(update: Update, context: Ctx, user, link: str) -> FetchedPage | None:
    """Fetch a page for a user, with the on/off switch, rate limit and friendly errors."""
    s = svc(context)
    if s.fetcher is None:
        await reply(update, "Reading web pages is turned off on this bot.")
        return None
    if not s.fetch_ok(user.id):
        await reply(update, "You have looked up several pages recently. Please try again in a while.")
        return None
    try:
        return await s.fetcher.fetch(link)
    except FetchError as exc:
        await reply(update, str(exc))
        return None


def preview(guess: ProfileGuess) -> str:
    def line(label: str, value: str) -> str:
        return f"{label}: {escape(value, quote=False)}" if value else ""

    emails = ", ".join(guess.emails[:2])
    rows = [
        line("Name", guess.name),
        line("Title", guess.title),
        line("Email on the page", emails),
        line("Research", ", ".join(guess.keywords[:6])),
        line("Scholar link", guess.scholar_url),
        line("Lab link", guess.lab_url),
    ]
    return "\n".join(r for r in rows if r)


@guarded
async def fetch_cmd(update: Update, context: Ctx, user):
    link = (context.args[0] if context.args else "").strip()
    if not link:
        await reply(
            update,
            "Usage: /fetch <link to a professor's official page>\nI read what the page says "
            "and offer it as a starting point for /add. Nothing is saved until you confirm.",
        )
        return
    try:
        link = V.url(link)
    except ValueError as exc:
        await reply(update, str(exc))
        return
    await reply(update, "Reading the page...")
    page = await load_page(update, context, user, link)
    if page is None:
        return
    guess = parse_profile(page.html, page.url)
    if guess.empty:
        await reply(
            update,
            "I could not find a name, email or research area on that page. "
            "You can still add the professor by hand with /add.",
        )
        return
    context.user_data["fetched"] = guess
    kb = Markup([[Btn("Use these details in /add", callback_data="fa:go")]])
    await reply(
        update,
        "<b>Found on the page</b>\n"
        + preview(guess)
        + "\n\nPages are laid out differently, so check this before saving. Moderators will compare it with the page.",
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
        disable_web_page_preview=True,
    )
