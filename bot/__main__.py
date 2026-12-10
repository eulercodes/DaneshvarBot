"""Entry point: ``python -m bot``."""

from __future__ import annotations

import logging
import sys

from telegram import Update

from .app import build_application, setup_logging
from .config import ConfigError, load_config


def main() -> int:
    try:
        config = load_config()
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2
    setup_logging(config.log_level)
    log = logging.getLogger("daneshvar")
    mode = "public" if config.is_public else f"private ({len(config.allowed_user_ids)} allowed user(s))"
    log.info("Starting DaneshvarBot in %s mode", mode)
    app = build_application(config)
    app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
