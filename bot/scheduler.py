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
from .keyboards import digest_buttons
from .repo import UserRec

log = logging.getLogger(__name__)


def job_name(user_id: int) -> str:
    return f"digest:{user_id}"


def schedule_user(job_queue: JobQueue | None, services, user: UserRec | None) -> None:
    """(Re)schedule one user's daily digest according to their settings."""
    if job_queue is None or user is None:
        return
    for job in job_queue.get_jobs_by_name(job_name(user.id)):
        job.schedule_removal()
    if not (user.digest_enabled and user.consented and not user.banned):
        return
    when = time(user.digest_hour, user.digest_minute, tzinfo=ZoneInfo(user.timezone))
    job_queue.run_daily(
        digest_job,
        when,
        name=job_name(user.id),
        data=user.id,
        chat_id=user.chat_id,
        job_kwargs={"misfire_grace_time": 3600, "coalesce": True},
    )


async def digest_job(context) -> None:
    services = context.application.bot_data["svc"]
    user = await services.repo.get_user(context.job.data)
    if user is None or not user.digest_enabled or user.banned:
        return
    try:
        profs = await services.repo.list_trackings(user.id, user.scoring_weights)
        today = services.today_for(user)
        d = dg.build(profs, today)
        if d.empty:
            return
        kb = Markup(digest_buttons(d.focus(), today)) if d.focus() else None
        await context.bot.send_message(
            user.chat_id,
            dg.render(d, today),
            parse_mode=ParseMode.HTML,
            reply_markup=kb,
            disable_web_page_preview=True,
        )
    except Forbidden:
        log.info("User %s blocked the bot; disabling digest", user.id)
        await services.repo.update_user(user.id, digest_enabled=False)
    except Exception:  # noqa: BLE001
        log.exception("Digest failed for user %s", user.id)


async def schedule_all(job_queue: JobQueue | None, services) -> int:
    users = await services.repo.digest_users()
    for user in users:
        schedule_user(job_queue, services, user)
    return len(users)


OPENALEX_JOB = "openalex-refresh"


def schedule_openalex(job_queue: JobQueue | None, services) -> bool:
    """Refresh stale OpenAlex metrics once a day at 03:30 UTC, in small batches."""
    if job_queue is None or services.openalex is None:
        return False
    for job in job_queue.get_jobs_by_name(OPENALEX_JOB):
        job.schedule_removal()
    job_queue.run_daily(openalex_job, time(3, 30, tzinfo=ZoneInfo("UTC")), name=OPENALEX_JOB)
    return True


async def openalex_job(context) -> None:
    from .enrich import refresh_due

    services = context.application.bot_data["svc"]
    cfg = services.config
    try:
        await refresh_due(
            services.repo, services.openalex, days=cfg.openalex_refresh_days, batch=cfg.openalex_batch
        )
    except Exception:  # noqa: BLE001
        log.exception("OpenAlex refresh job failed")
