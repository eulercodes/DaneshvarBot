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

from .config import Config
from .handlers import add, browse, card, onboarding
from .scheduler import schedule_all
from .services import Services
from .store import Store

log = logging.getLogger(__name__)

COMMANDS = [
    BotCommand("add", "Add a professor"),
    BotCommand("find", "Search professors"),
    BotCommand("list", "Browse lists"),
    BotCommand("today", "What needs attention"),
    BotCommand("top", "Best matches"),
    BotCommand("deadlines", "Upcoming deadlines"),
    BotCommand("stats", "Pipeline overview"),
    BotCommand("digest", "Daily digest settings"),
    BotCommand("timezone", "Set timezone"),
    BotCommand("connect", "Link your Google Sheet"),
    BotCommand("help", "Show help"),
]

_TOKEN_RE = re.compile(r"\d{6,}:[A-Za-z0-9_-]{30,}")


class RedactTokens(logging.Filter):
    """Telegram bot tokens appear in request URLs; never let them reach a log file."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = _TOKEN_RE.sub("<token>", str(record.msg))
        if record.args:
            record.args = tuple(_TOKEN_RE.sub("<token>", a) if isinstance(a, str) else a for a in record.args)
        return True


def setup_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    for handler in logging.getLogger().handlers:
        handler.addFilter(RedactTokens())
    for noisy in ("httpx", "httpcore", "apscheduler", "gspread", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


async def _post_init(app: Application) -> None:
    await app.bot.set_my_commands(COMMANDS)
    n = schedule_all(app.job_queue, app.bot_data["svc"])
    log.info("Scheduled digests for %d user(s)", n)


async def _on_error(update: object, context) -> None:
    log.error("Unhandled exception", exc_info=context.error)


def build_application(config: Config) -> Application:
    builder = ApplicationBuilder().token(config.token).post_init(_post_init)
    if config.proxy_url:
        builder = builder.proxy(config.proxy_url).get_updates_proxy(config.proxy_url)
    app = builder.build()
    store = Store(config.database_path)
    app.bot_data["svc"] = Services(config, store)

    app.add_handler(add.handler())
    for name, fn in (
        ("start", onboarding.start),
        ("help", onboarding.help_cmd),
        ("connect", onboarding.connect),
        ("disconnect", onboarding.disconnect),
        ("privacy", onboarding.privacy),
        ("timezone", onboarding.timezone_cmd),
        ("digest", onboarding.digest_cmd),
        ("list", browse.list_cmd),
        ("find", browse.find_cmd),
        ("top", browse.top_cmd),
        ("deadlines", browse.deadlines_cmd),
        ("today", browse.today_cmd),
        ("stats", browse.stats_cmd),
    ):
        app.add_handler(CommandHandler(name, fn))

    app.add_handler(CallbackQueryHandler(onboarding.disconnect_cb, pattern=r"^dc:(yes|no)$"))
    app.add_handler(CallbackQueryHandler(browse.list_cb, pattern=r"^l:[a-z]+:\d+$"))
    app.add_handler(CallbackQueryHandler(browse.open_card_cb, pattern=r"^c:[MD]:\d+:[0-9a-f]{6}$"))
    app.add_handler(CallbackQueryHandler(card.menu_cb, pattern=r"^m:[a-z]+:[MD]:\d+:[0-9a-f]{6}$"))
    app.add_handler(CallbackQueryHandler(card.action_cb, pattern=r"^a:[a-z]{2}:[MD]:\d+:[0-9a-f]{6}(:\w+)?$"))
    app.add_handler(CallbackQueryHandler(card.note_cb, pattern=r"^n:[MD]:\d+:[0-9a-f]{6}$"))
    app.add_handler(CallbackQueryHandler(card.draft_cb, pattern=r"^d:[a-z]+:[MD]:\d+:[0-9a-f]{6}$"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, onboarding.on_text))
    app.add_error_handler(_on_error)
    return app
