"""Shared handler plumbing: access control, rate limiting, error translation."""

from __future__ import annotations

import functools
import logging
from collections.abc import Awaitable, Callable

from telegram import Update
from telegram.error import BadRequest
from telegram.ext import ContextTypes

from ..services import Services
from ..sheets import Tracker, TrackerError
from ..store import User

log = logging.getLogger(__name__)

Ctx = ContextTypes.DEFAULT_TYPE


def svc(context: Ctx) -> Services:
    return context.application.bot_data["svc"]


async def reply(update: Update, text: str, **kwargs):
    """Reply to a message or, for callbacks, to the message the button is on."""
    if update.callback_query and update.callback_query.message:
        return await update.callback_query.message.reply_text(text, **kwargs)
    return await update.effective_message.reply_text(text, **kwargs)


async def notify(update: Update, text: str):
    """Short toast for callbacks, normal reply for commands."""
    if update.callback_query:
        await update.callback_query.answer(text[:190], show_alert=len(text) > 60)
    else:
        await update.effective_message.reply_text(text)


def guarded(fn: Callable[..., Awaitable]):
    """Allow-list, rate limit and friendly error handling for every handler."""

    @functools.wraps(fn)
    async def wrapper(update: Update, context: Ctx, *args, **kwargs):
        user = update.effective_user
        if user is None:
            return None
        s = svc(context)
        if not s.is_allowed(user.id):
            await notify(update, "This bot is private. Ask its owner for access.")
            return None
        if not s.rate_ok(user.id):
            await notify(update, "Slow down a little, then try again.")
            return None
        try:
            return await fn(update, context, *args, **kwargs)
        except TrackerError as exc:
            await notify(update, str(exc))
        except BadRequest as exc:
            if "not modified" in str(exc).lower():
                if update.callback_query:
                    await update.callback_query.answer()
            else:
                log.warning("BadRequest in %s: %s", fn.__name__, exc)
                await notify(update, "Telegram rejected that message. Please try again.")
        except Exception:
            log.exception("Unhandled error in %s", fn.__name__)
            await notify(update, "Something went wrong. Please try again in a moment.")
        return None

    return wrapper


async def connected(update: Update, context: Ctx) -> tuple[Services, User, Tracker] | None:
    """Return (services, user, tracker) or tell the user to /connect."""
    s = svc(context)
    user = s.store.get(update.effective_user.id)
    if user is None or not user.sheet_id:
        await notify(update, "No sheet connected yet. Send /connect to set one up.")
        return None
    return s, user, s.tracker_for(user)
