"""Per-user daily digest jobs."""

from __future__ import annotations

import logging
from datetime import time
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardMarkup as Markup
from telegram.constants import ParseMode
from telegram.error import Forbidden
from telegram.ext import JobQueue

from . import digest as dg
from .keyboards import open_buttons
from .sheets import TrackerError
from .store import User

log = logging.getLogger(__name__)


def job_name(user_id: int) -> str:
    return f"digest:{user_id}"


def schedule_user(job_queue: JobQueue | None, services, user: User | None) -> None:
    """(Re)schedule one user's daily digest according to their settings."""
    if job_queue is None or user is None:
        return
    for job in job_queue.get_jobs_by_name(job_name(user.user_id)):
        job.schedule_removal()
    if not (user.digest_enabled and user.sheet_id):
        return
    when = time(user.digest_hour, user.digest_minute, tzinfo=ZoneInfo(user.timezone))
    job_queue.run_daily(
        digest_job,
        when,
        name=job_name(user.user_id),
        data=user.user_id,
        chat_id=user.chat_id,
        job_kwargs={"misfire_grace_time": 3600, "coalesce": True},
    )


async def digest_job(context) -> None:
    services = context.application.bot_data["svc"]
    user = services.store.get(context.job.data)
    if user is None or not user.sheet_id or not user.digest_enabled:
        return
    try:
        tracker = services.tracker_for(user)
        profs = await services.run(tracker.professors, None, True)
        today = services.today_for(user)
        d = dg.build(profs, today)
        if d.empty:
            return
        text = dg.render(d, today)
        kb = Markup(open_buttons(d.focus())) if d.focus() else None
        await context.bot.send_message(
            user.chat_id,
            text,
            parse_mode=ParseMode.HTML,
            reply_markup=kb,
            disable_web_page_preview=True,
        )
    except Forbidden:
        log.info("User %s blocked the bot; disabling digest", user.user_id)
        services.store.set_digest_enabled(user.user_id, False)
    except TrackerError as exc:
        log.warning("Digest skipped for %s: %s", user.user_id, exc)
    except Exception:
        log.exception("Digest failed for user %s", user.user_id)


def schedule_all(job_queue: JobQueue | None, services) -> int:
    users = services.store.all()
    for user in users:
        schedule_user(job_queue, services, user)
    return len(users)
