"""Setup check: ``python -m bot.doctor``.

Verifies configuration, the database connection and migrations, and that at least one
admin exists, then prints plain-language results.
"""

from __future__ import annotations

import asyncio
import sys

from .config import ConfigError, load_config
from .db import make_pool, migrate
from .repo import Repo


async def _check() -> int:
    try:
        config = load_config()
    except ConfigError as exc:
        print(f"Configuration problem: {exc}")
        return 1
    print(f"Admins: {', '.join(str(a) for a in sorted(config.admin_ids))}")
    print(f"Mode: {'public' if config.is_public else 'private (allow-list)'}")
    pool = make_pool(config.database_url, 1)
    try:
        await pool.open(wait=True, timeout=10)
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL: cannot connect to the database ({type(exc).__name__}). Check DATABASE_URL.")
        return 1
    try:
        applied = await migrate(pool)
        print(f"Migrations: {'applied ' + str(applied) if applied else 'up to date'}")
        stats = await Repo(pool, config.admin_ids).stats()
        print("OK: " + ", ".join(f"{k} {v}" for k, v in stats.items()))
    finally:
        await pool.close()
    return 0


def main() -> int:
    return asyncio.run(_check())


if __name__ == "__main__":
    sys.exit(main())
