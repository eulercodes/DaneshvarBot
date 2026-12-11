"""PostgreSQL connection pool and migrations."""

from __future__ import annotations

import logging
from importlib import resources

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

log = logging.getLogger(__name__)


def make_pool(database_url: str, max_size: int = 4) -> AsyncConnectionPool:
    """A small pool: this bot is meant to run next to a modest Postgres on a small server."""
    return AsyncConnectionPool(
        database_url,
        min_size=1,
        max_size=max_size,
        open=False,
        kwargs={"row_factory": dict_row, "autocommit": True},
    )


def _migrations() -> list[tuple[int, str]]:
    found = []
    for item in resources.files("bot.migrations").iterdir():
        name = item.name
        if name.endswith(".sql") and name[:3].isdigit():
            found.append((int(name[:3]), item.read_text(encoding="utf-8")))
    return sorted(found)


async def migrate(pool: AsyncConnectionPool) -> list[int]:
    """Apply any migrations not yet recorded. Returns the versions applied."""
    applied: list[int] = []
    async with pool.connection() as conn:
        await conn.execute("SELECT pg_advisory_lock(727001)")  # one migrator at a time
        try:
            await conn.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations ("
                "version integer PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"
            )
            cur = await conn.execute("SELECT version FROM schema_migrations")
            done = {r["version"] for r in await cur.fetchall()}
            for version, sql in _migrations():
                if version in done:
                    continue
                async with conn.transaction():
                    await conn.execute(sql)
                    await conn.execute("INSERT INTO schema_migrations (version) VALUES (%s)", (version,))
                log.info("Applied migration %03d", version)
                applied.append(version)
        finally:
            await conn.execute("SELECT pg_advisory_unlock(727001)")
    return applied
