"""Application wiring."""

from __future__ import annotations

import logging
import re

from telegram import BotCommand
from telegram.ext import (
    Application,
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    MessageHandler,
    filters,
)

from . import menu as menu_labels
from .config import Config
from .db import make_pool, migrate
from .handlers import add, browse, card, catalog, data, fetch, menu, moderation, onboarding, programs
from .openalex import OpenAlexClient
from .pagefetch import PageFetcher
from .repo import Repo
from .scheduler import schedule_all, schedule_openalex
from .services import Services

log = logging.getLogger(__name__)

COMMANDS = [
    BotCommand("find", "Search the catalog"),
    BotCommand("add", "Add a professor"),
    BotCommand("fetch", "Prefill a professor from a page"),
    BotCommand("list", "Your professors by status"),
    BotCommand("today", "What needs attention"),
    BotCommand("top", "Your best matches"),
    BotCommand("deadlines", "Upcoming deadlines"),
    BotCommand("stats", "Your pipeline overview"),
    BotCommand("calendar", "Deadlines as a calendar file"),
    BotCommand("catalog", "Shared catalog numbers"),
    BotCommand("checklist", "Getting-started steps"),
    BotCommand("menu", "Show menu buttons"),
    BotCommand("uni", "Professors at a university"),
    BotCommand("programs", "Search programs and deadlines"),
    BotCommand("addprogram", "Add a program"),
    BotCommand("export", "Download your data"),
    BotCommand("import", "Import a Daneshvar sheet"),
    BotCommand("weights", "Score weights"),
    BotCommand("digest", "Daily digest settings"),
    BotCommand("timezone", "Set timezone"),
    BotCommand("privacy", "What is stored"),
    BotCommand("help", "Show help"),
]

_SECRET_RES = (
    re.compile(r"\d{6,}:[A-Za-z0-9_-]{30,}"),  # Telegram bot token
    re.compile(r"(?<=://)[^:/@\s]+:[^@\s]+(?=@)"),  # user:password in a database URL
)


class RedactSecrets(logging.Filter):
    """Bot tokens appear in request URLs and DB passwords in connection strings; keep both out of logs."""

    @staticmethod
    def _clean(value: str) -> str:
        for pattern in _SECRET_RES:
            value = pattern.sub("<redacted>", value)
        return value

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = self._clean(str(record.msg))
        if record.args:
            record.args = tuple(self._clean(a) if isinstance(a, str) else a for a in record.args)
        return True


def setup_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    for handler in logging.getLogger().handlers:
        handler.addFilter(RedactSecrets())
    for noisy in ("httpx", "httpcore", "apscheduler", "psycopg", "psycopg.pool", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


async def _post_init(app: Application) -> None:
    services: Services = app.bot_data["svc"]
    await services.repo.pool.open(wait=True, timeout=30)
    applied = await migrate(services.repo.pool)
    if applied:
        log.info("Database migrated: %s", applied)
    await app.bot.set_my_commands(COMMANDS)
    n = await schedule_all(app.job_queue, services)
    if schedule_openalex(app.job_queue, services):
        log.info("OpenAlex refresh scheduled (daily 03:30 UTC)")
    log.info("Scheduled digests for %d user(s)", n)


async def _post_shutdown(app: Application) -> None:
    services = app.bot_data["svc"]
    if services.openalex is not None:
        await services.openalex.close()
    if services.fetcher is not None:
        await services.fetcher.close()
    await services.repo.pool.close()


async def _on_error(update: object, context) -> None:
    log.error("Unhandled exception", exc_info=context.error)


def build_application(config: Config) -> Application:
    builder = ApplicationBuilder().token(config.token).post_init(_post_init).post_shutdown(_post_shutdown)
    if config.proxy_url:
        builder = builder.proxy(config.proxy_url).get_updates_proxy(config.proxy_url)
    app = builder.build()
    pool = make_pool(config.database_url, config.db_pool_max)
    openalex = OpenAlexClient(config.openalex_mailto) if config.openalex_enabled else None
    fetcher = PageFetcher() if config.pagefetch_enabled else None
    app.bot_data["svc"] = Services(config, Repo(pool, config.admin_ids), openalex, fetcher)

    app.add_handler(add.handler())
    app.add_handler(catalog.handler())
    app.add_handler(programs.add_handler())
    app.add_handler(programs.edit_handler())
    commands = (
        ("start", onboarding.start),
        ("help", onboarding.help_cmd),
        ("privacy", onboarding.privacy),
        ("timezone", onboarding.timezone_cmd),
        ("digest", onboarding.digest_cmd),
        ("weights", onboarding.weights_cmd),
        ("me", onboarding.me_cmd),
        ("delete_account", onboarding.delete_account),
        ("fetch", fetch.fetch_cmd),
        ("programs", programs.programs_cmd),
        ("find", browse.find_cmd),
        ("uni", browse.uni_cmd),
        ("list", browse.list_cmd),
        ("top", browse.top_cmd),
        ("deadlines", browse.deadlines_cmd),
        ("today", browse.today_cmd),
        ("stats", browse.stats_cmd),
        ("calendar", data.calendar_cmd),
        ("catalog", browse.catalog_cmd),
        ("checklist", onboarding.checklist_cmd),
        ("menu", menu.menu_cmd),
        ("hidemenu", menu.hidemenu_cmd),
        ("export", data.export_cmd),
        ("import", data.import_cmd),
        ("cancel", data.cancel_cmd),
        ("queue", moderation.queue_cmd),
        ("promote", moderation.promote),
        ("demote", moderation.demote),
        ("ban", moderation.ban),
        ("unban", moderation.unban),
        ("staff", moderation.staff_cmd),
        ("adminstats", moderation.adminstats_cmd),
    )
    for name, fn in commands:
        app.add_handler(CommandHandler(name, fn))

    callbacks = (
        (onboarding.consent_cb, r"^consent:yes$"),
        (onboarding.delete_cb, r"^dc:(yes|no)$"),
        (browse.list_cb, r"^l:[a-z]+:\d+$"),
        (browse.open_card_cb, r"^c:\d+$"),
        (browse.university_cb, r"^uv:\d+$"),
        (catalog.public_cb, r"^p:\d+$"),
        (programs.program_cb, r"^g:\d+$"),
        (programs.link_cb, r"^pl:\d+:\d+$"),
        (catalog.track_cb, r"^t:\d+:[MD]$"),
        (card.menu_cb, r"^m:[a-z]+:\d+$"),
        (card.action_cb, r"^a:[a-z]{2}:\d+(:\w+)?$"),
        (card.note_cb, r"^n:\d+$"),
        (card.undo_cb, r"^z:\d+$"),
        (card.digest_snooze_cb, r"^ds:\d+:\d+$"),
        (card.digest_done_cb, r"^dd:\d+$"),
        (card.draft_cb, r"^d:[a-z]+:\d+$"),
        (card.untrack_cb, r"^x:\d+:y$"),
        (moderation.openalex_start, r"^oa:\d+$"),
        (moderation.openalex_pick, r"^oal:\d+:\d+$"),
        (moderation.openalex_refresh, r"^oar:\d+$"),
        (moderation.openalex_unlink, r"^oau:\d+$"),
        (moderation.check_page_cb, r"^qv:\d+$"),
        (moderation.queue_cb, r"^(q:[pcug]:\d+:(ok|okx|no|hide)|qr:[pcug]:\d+:[a-z]+|qb:[pcug]:\d+)$"),
    )
    for fn, pattern in callbacks:
        app.add_handler(CallbackQueryHandler(fn, pattern=pattern))
    app.add_handler(MessageHandler(filters.Document.ALL, data.on_document))
    app.add_handler(MessageHandler(filters.Regex(menu_labels.PATTERN), menu.menu_router))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, onboarding.on_text))
    app.add_error_handler(_on_error)
    return app
