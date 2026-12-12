"""OpenAlex client (https://docs.openalex.org). Open data, no scraping.

OpenAlex is a free, open index of scholarly works and authors. We use it for h-index, citation
counts and a professor's most cited papers. Numbers differ from Google Scholar's, so everything shown
is labelled with its source and the date it was checked.

Politeness: requests are serialised with a small gap, carry a contact address (the "polite pool"),
have timeouts, and responses are size-limited.
"""

from __future__ import annotations

import asyncio
import re
import time
from dataclasses import dataclass, field

import httpx

from .text import norm_org, norm_person

BASE = "https://api.openalex.org"
AUTHOR_ID_RE = re.compile(r"^A\d+$")
MAX_BYTES = 1_000_000
MIN_GAP_SECONDS = 0.2


class OpenAlexError(Exception):
    """A problem talking to OpenAlex, with a message that is safe to show to staff."""


def author_id(value: str) -> str:
    """Accept 'A123', a numeric id or an https://openalex.org/A123 link; return 'A123'."""
    value = (value or "").strip()
    value = value.rsplit("/", 1)[-1]
    if value.isdigit():
        value = "A" + value
    if not AUTHOR_ID_RE.match(value):
        raise ValueError("That is not a valid OpenAlex author id.")
    return value


def work_id(value: str) -> str:
    return (value or "").rsplit("/", 1)[-1]


@dataclass
class Author:
    id: str
    name: str
    works: int = 0
    citations: int = 0
    h_index: int | None = None
    i10_index: int | None = None
    institutions: list[str] = field(default_factory=list)


@dataclass
class Work:
    id: str
    title: str
    year: int | None
    citations: int
    url: str | None


def _int(value) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def parse_author(raw: dict) -> Author | None:
    try:
        aid = author_id(raw.get("id") or "")
    except ValueError:
        return None
    stats = raw.get("summary_stats") or {}
    insts = raw.get("last_known_institutions") or (
        [raw["last_known_institution"]] if raw.get("last_known_institution") else []
    )
    names = [i.get("display_name") for i in insts if isinstance(i, dict) and i.get("display_name")]
    return Author(
        id=aid,
        name=str(raw.get("display_name") or "").strip(),
        works=_int(raw.get("works_count")) or 0,
        citations=_int(raw.get("cited_by_count")) or 0,
        h_index=_int(stats.get("h_index")),
        i10_index=_int(stats.get("i10_index")),
        institutions=names,
    )


def parse_work(raw: dict) -> Work | None:
    title = " ".join(str(raw.get("title") or raw.get("display_name") or "").split())
    wid = work_id(raw.get("id") or "")
    if not title or not wid:
        return None
    loc = raw.get("primary_location") or {}
    url = raw.get("doi") or loc.get("landing_page_url")
    if url and not str(url).startswith(("http://", "https://")):
        url = None
    return Work(
        wid, title[:300], _int(raw.get("publication_year")), _int(raw.get("cited_by_count")) or 0, url
    )


def affiliation_matches(author: Author, university: str) -> bool:
    """True when an affiliation of the author shares its distinctive words with the university name."""
    stop = {"of", "the", "and", "de", "university", "universite", "universität", "institute", "technology"}
    want = {t for t in norm_org(university).split() if t not in stop and len(t) > 2}
    if not want:
        return False
    for inst in author.institutions:
        have = set(norm_org(inst).split())
        overlap = want & have
        if want <= have or (overlap and len(overlap) >= min(2, len(want))):
            return True
    return False


def name_score(author: Author, name: str) -> float:
    a, b = set(norm_person(author.name).split()), set(norm_person(name).split())
    return len(a & b) / max(1, len(b)) if b else 0.0


def rank_candidates(authors: list[Author], name: str, university: str) -> list[Author]:
    def key(a: Author):
        return (affiliation_matches(a, university), name_score(a, name), a.citations)

    return sorted(authors, key=key, reverse=True)


class OpenAlexClient:
    def __init__(self, mailto: str | None = None, transport: httpx.AsyncBaseTransport | None = None):
        self._mailto = mailto
        self._client = httpx.AsyncClient(
            base_url=BASE,
            timeout=httpx.Timeout(10.0),
            transport=transport,
            headers={"User-Agent": f"DaneshvarBot (mailto:{mailto})" if mailto else "DaneshvarBot"},
            follow_redirects=False,
        )
        self._lock = asyncio.Lock()
        self._last = 0.0

    async def close(self) -> None:
        await self._client.aclose()

    async def _get(self, path: str, params: dict) -> dict:
        if self._mailto:
            params = {**params, "mailto": self._mailto}
        async with self._lock:  # one request at a time, with a small gap
            wait = MIN_GAP_SECONDS - (time.monotonic() - self._last)
            if wait > 0:
                await asyncio.sleep(wait)
            try:
                resp = await self._client.get(path, params=params)
            except httpx.TimeoutException as exc:
                raise OpenAlexError("OpenAlex took too long to answer.") from exc
            except httpx.HTTPError as exc:
                raise OpenAlexError("Could not reach OpenAlex.") from exc
            finally:
                self._last = time.monotonic()
        if resp.status_code == 404:
            raise OpenAlexError("OpenAlex has no such record.")
        if resp.status_code == 429:
            raise OpenAlexError("OpenAlex is rate limiting requests. Try again later.")
        if resp.status_code >= 400:
            raise OpenAlexError(f"OpenAlex returned an error ({resp.status_code}).")
        if len(resp.content) > MAX_BYTES:
            raise OpenAlexError("OpenAlex sent an unexpectedly large response.")
        try:
            return resp.json()
        except ValueError as exc:
            raise OpenAlexError("OpenAlex sent an unreadable response.") from exc

    async def search_authors(self, name: str, university: str = "", limit: int = 5) -> list[Author]:
        data = await self._get(
            "/authors",
            {
                "search": name,
                "per-page": 15,
                "select": "id,display_name,works_count,cited_by_count,summary_stats,last_known_institutions",
            },
        )
        authors = [a for a in (parse_author(r) for r in data.get("results") or []) if a]
        return rank_candidates(authors, name, university)[:limit]

    async def get_author(self, aid: str) -> Author:
        data = await self._get(
            f"/authors/{author_id(aid)}",
            {"select": "id,display_name,works_count,cited_by_count,summary_stats,last_known_institutions"},
        )
        author = parse_author(data)
        if author is None:
            raise OpenAlexError("OpenAlex sent an unexpected record.")
        return author

    async def top_works(self, aid: str, limit: int = 5) -> list[Work]:
        data = await self._get(
            "/works",
            {
                "filter": f"author.id:{author_id(aid)}",
                "sort": "cited_by_count:desc",
                "per-page": limit,
                "select": "id,title,display_name,publication_year,cited_by_count,doi,primary_location",
            },
        )
        return [w for w in (parse_work(r) for r in data.get("results") or []) if w][:limit]
