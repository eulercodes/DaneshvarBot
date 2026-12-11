"""Fixtures. Repository tests run against a real PostgreSQL (set DATABASE_URL_TEST)."""

from __future__ import annotations

import os
from datetime import date

import pytest
import pytest_asyncio

from bot.db import make_pool, migrate
from bot.repo import Repo

TODAY = date(2026, 12, 9)
DB_URL = os.environ.get("DATABASE_URL_TEST")
needs_db = pytest.mark.skipif(not DB_URL, reason="DATABASE_URL_TEST not set")

TABLES = "audit_log, change_requests, trackings, professors, universities, users"


@pytest.fixture
def today():
    return TODAY


@pytest_asyncio.fixture
async def pool():
    if not DB_URL:
        pytest.skip("DATABASE_URL_TEST not set")
    p = make_pool(DB_URL)
    await p.open(wait=True, timeout=10)
    await migrate(p)
    async with p.connection() as conn:
        await conn.execute(f"TRUNCATE {TABLES} RESTART IDENTITY CASCADE")
    yield p
    await p.close()


ADMIN_ID = 1


@pytest_asyncio.fixture
async def repo(pool):
    return Repo(pool, admin_ids=frozenset({ADMIN_ID}))


async def make_user(repo: Repo, uid: int, name: str | None = None):
    await repo.upsert_user(uid, uid * 10, name or f"user{uid}", "UTC", 8, 0)
    await repo.update_user(uid, consented_at=True)
    return await repo.get_user(uid)


@pytest_asyncio.fixture
async def admin(repo):
    return await make_user(repo, ADMIN_ID, "admin")


@pytest_asyncio.fixture
async def alice(repo):
    return await make_user(repo, 2, "alice")


@pytest_asyncio.fixture
async def bob(repo):
    return await make_user(repo, 3, "bob")


async def approved_professor(repo, admin, name="Dr. Ada Lovelace", uni="Uni X", country="Germany", **fields):
    """Create a professor as staff (auto-approved) and return its id."""
    uid, _ = await repo.create_university(admin, uni, country)
    pid, _ = await repo.create_professor(admin, uid, name, fields)
    return pid
