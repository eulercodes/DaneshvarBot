"""Shared handler plumbing: access control, rate limiting, error translation."""

from __future__ import annotations

import functools
import logging
from collections.abc import Awaitable, Callable

import psycopg
from telegram import Update
from telegram.error import BadRequest, TelegramError
from telegram.ext import ContextTypes

from ..repo import UserRec
from ..services import Services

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


async def tell(bot, chat_id: int | None, text: str, **kwargs) -> bool:
    """Best-effort message to someone else (submitter, moderators). Never raises."""
    if chat_id is None:
        return False
    try:
        await bot.send_message(chat_id, text, **kwargs)
        return True
    except TelegramError as exc:
        log.info("Could not message chat %s: %s", chat_id, exc)
        return False


def guard(*, consent: bool = True, staff: bool = False, admin: bool = False):
    """Decorator: allow-list, rate limit, account checks and friendly errors.

    The wrapped handler is called as ``fn(update, context, user)`` where ``user`` is the
    caller's UserRec (None only for handlers declared with ``consent=False``).
    """

    def decorator(fn: Callable[..., Awaitable]):
        @functools.wraps(fn)
        async def wrapper(update: Update, context: Ctx):
            tg_user = update.effective_user
            if tg_user is None:
                return None
            s = svc(context)
            if not s.is_allowed(tg_user.id):
                await notify(update, "This bot is private. Ask its owner for access.")
                return None
            if not s.rate_ok(tg_user.id):
                await notify(update, "Slow down a little, then try again.")
                return None
            try:
                user: UserRec | None = await s.repo.get_user(tg_user.id)
                if user is not None and user.banned:
                    await notify(update, "Your account is suspended.")
                    return None
                if consent and (user is None or not user.consented):
                    await notify(update, "Please send /start first to set up your account.")
                    return None
                if staff and not (user and user.is_staff):
                    await notify(update, "Moderators only.")
                    return None
                if admin and not (user and user.is_admin):
                    await notify(update, "Admins only.")
                    return None
                return await fn(update, context, user)
            except ValueError as exc:
                await notify(update, str(exc))
            except BadRequest as exc:
                if "not modified" in str(exc).lower():
                    if update.callback_query:
                        await update.callback_query.answer()
                else:
                    log.warning("BadRequest in %s: %s", fn.__name__, exc)
                    await notify(update, "Telegram rejected that message. Please try again.")
            except psycopg.Error:
                log.exception("Database error in %s", fn.__name__)
                await notify(update, "The database had a problem. Please try again in a moment.")
            except Exception:  # noqa: BLE001
                log.exception("Unhandled error in %s", fn.__name__)
                await notify(update, "Something went wrong. Please try again in a moment.")
            return None

        return wrapper

    return decorator


guarded = guard()
