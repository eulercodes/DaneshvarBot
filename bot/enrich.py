"""Link professors to OpenAlex and keep their metrics and papers fresh."""

from __future__ import annotations

import logging

from .openalex import Author, OpenAlexClient, OpenAlexError, Work

log = logging.getLogger(__name__)


async def fetch_profile(client: OpenAlexClient, aid: str) -> tuple[Author, list[Work]]:
    author = await client.get_author(aid)
    works = await client.top_works(author.id)
    return author, works


async def link(repo, client: OpenAlexClient, actor: int, pid: int, aid: str) -> Author:
    """Moderator-confirmed link: fetch once and store."""
    author, works = await fetch_profile(client, aid)
    if not await repo.set_openalex(actor, pid, author, works):
        raise OpenAlexError("That professor is not an approved catalog entry.")
    return author


async def refresh_due(repo, client: OpenAlexClient, *, days: int, batch: int) -> tuple[int, int]:
    """Refresh linked professors whose data is older than ``days``. Returns (updated, failed)."""
    ok = failed = 0
    for row in await repo.due_openalex(days, batch):
        try:
            author, works = await fetch_profile(client, row["openalex_id"])
            await repo.set_openalex(None, row["id"], author, works)
            ok += 1
        except OpenAlexError as exc:
            failed += 1
            log.warning("OpenAlex refresh failed for professor %s: %s", row["id"], exc)
            await repo.postpone_openalex(row["id"], retry_in_days=1, refresh_days=days)
    if ok or failed:
        log.info("OpenAlex refresh: %d updated, %d failed", ok, failed)
    return ok, failed
