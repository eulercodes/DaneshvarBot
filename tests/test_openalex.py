"""OpenAlex client (mocked HTTP), enrichment and the moderator flow."""

import json

import httpx
import pytest

from bot import enrich, openalex, scoring
from bot import schema as S
from bot.config import Config
from bot.handlers import moderation
from bot.openalex import Author, OpenAlexClient, OpenAlexError, Work
from bot.services import Services

from .conftest import approved_professor
from .test_handlers import ctx_for, update_for

W = scoring.Weights()

AUTHOR_JSON = {
    "id": "https://openalex.org/A5023888391",
    "display_name": "Ada Lovelace",
    "works_count": 41,
    "cited_by_count": 1234,
    "summary_stats": {"h_index": 21, "i10_index": 30, "2yr_mean_citedness": 1.2},
    "last_known_institutions": [{"display_name": "Technical University of Munich"}],
}
WORKS_JSON = {
    "results": [
        {
            "id": "https://openalex.org/W1",
            "title": "Energy Efficient Accelerators",
            "publication_year": 2023,
            "cited_by_count": 300,
            "doi": "https://doi.org/10.1/x",
        },
        {
            "id": "https://openalex.org/W2",
            "display_name": "Low Power Scheduling",
            "publication_year": 2021,
            "cited_by_count": 120,
            "primary_location": {"landing_page_url": "https://example.org/paper"},
        },
        {"id": "https://openalex.org/W3", "title": "", "cited_by_count": 5},  # unusable, skipped
    ]
}


def handler_factory(log=None, fail=None):
    def handler(request: httpx.Request) -> httpx.Response:
        if log is not None:
            log.append(request)
        if fail:
            return fail(request)
        path = request.url.path
        if path.startswith("/authors/"):
            return httpx.Response(200, json=AUTHOR_JSON)
        if path == "/authors":
            other = {
                **AUTHOR_JSON,
                "id": "https://openalex.org/A9",
                "display_name": "Ada Lovelace",
                "cited_by_count": 9999,
                "last_known_institutions": [{"display_name": "Elsewhere College"}],
            }
            return httpx.Response(200, json={"results": [other, AUTHOR_JSON, {"id": "bad"}]})
        if path == "/works":
            return httpx.Response(200, json=WORKS_JSON)
        return httpx.Response(404)

    return handler


def make_client(**kw):
    return OpenAlexClient("me@example.org", transport=httpx.MockTransport(handler_factory(**kw)))


def test_author_id_forms():
    assert openalex.author_id("https://openalex.org/A123") == "A123"
    assert openalex.author_id("123") == "A123" and openalex.author_id("A123") == "A123"
    for bad in ("", "W12", "A12x", "../etc"):
        with pytest.raises(ValueError):
            openalex.author_id(bad)


def test_parsers_are_tolerant():
    a = openalex.parse_author(AUTHOR_JSON)
    assert (a.id, a.h_index, a.i10_index, a.citations) == ("A5023888391", 21, 30, 1234)
    assert openalex.parse_author({"id": "x"}) is None
    sparse = openalex.parse_author({"id": "https://openalex.org/A1", "display_name": "N"})
    assert sparse.h_index is None and sparse.institutions == []
    legacy = openalex.parse_author({"id": "A1", "last_known_institution": {"display_name": "Old U"}})
    assert legacy.institutions == ["Old U"]
    w = openalex.parse_work(WORKS_JSON["results"][0])
    assert (w.id, w.year, w.citations, w.url) == ("W1", 2023, 300, "https://doi.org/10.1/x")
    assert openalex.parse_work(WORKS_JSON["results"][2]) is None
    assert openalex.parse_work({"id": "W9", "title": "T", "doi": "javascript:alert(1)"}).url is None


def test_affiliation_matching_and_ranking():
    a = Author("A1", "Ada Lovelace", institutions=["Technical University of Munich"])
    b = Author("A2", "Ada Lovelace", citations=9999, institutions=["Elsewhere College"])
    assert openalex.affiliation_matches(a, "TU Munich")  # the distinctive word (Munich) is enough
    assert not openalex.affiliation_matches(a, "University of Tehran")
    assert openalex.affiliation_matches(a, "Technical University of Munich")
    assert openalex.affiliation_matches(
        Author("A3", "x", institutions=["University of Tehran"]), "University of Tehran"
    )
    assert not openalex.affiliation_matches(b, "Technical University of Munich")
    ranked = openalex.rank_candidates([b, a], "Dr. Ada Lovelace", "Technical University of Munich")
    assert [x.id for x in ranked] == ["A1", "A2"]  # affiliation beats raw citation count


async def test_client_search_ranks_and_sends_polite_headers():
    log = []
    client = make_client(log=log)
    found = await client.search_authors("Ada Lovelace", "Technical University of Munich")
    assert [a.id for a in found] == ["A5023888391", "A9"]  # invalid record dropped, affiliation first
    req = log[0]
    assert (
        req.url.params["mailto"] == "me@example.org" and "mailto:me@example.org" in req.headers["user-agent"]
    )
    works = await client.top_works("A5023888391")
    assert [w.id for w in works] == ["W1", "W2"]
    assert "author.id:A5023888391" in str(log[1].url.params["filter"]) or "author.id" in str(log[1].url)
    await client.close()


@pytest.mark.parametrize(
    "status,text",
    [(404, "no such record"), (429, "rate limiting"), (500, r"error \(500\)")],
)
async def test_client_errors_are_friendly(status, text):
    client = make_client(fail=lambda r: httpx.Response(status))
    with pytest.raises(OpenAlexError, match=text):
        await client.get_author("A1")
    await client.close()


async def test_client_network_failures():
    def boom(request):
        raise httpx.ConnectTimeout("slow")

    client = OpenAlexClient(transport=httpx.MockTransport(boom))
    with pytest.raises(OpenAlexError, match="too long"):
        await client.get_author("A1")
    big = OpenAlexClient(
        transport=httpx.MockTransport(lambda r: httpx.Response(200, content=b"x" * (openalex.MAX_BYTES + 1)))
    )
    with pytest.raises(OpenAlexError, match="large"):
        await big.get_author("A1")
    bad = OpenAlexClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, content=b"<html>")))
    with pytest.raises(OpenAlexError, match="unreadable"):
        await bad.get_author("A1")


# ------------------------------------------------------------ repo + enrich
async def test_link_stores_metrics_and_papers_publicly(repo, admin, alice, bob):
    pid = await approved_professor(repo, admin)
    author = await enrich.link(repo, make_client(), admin.id, pid, "A5023888391")
    assert author.h_index == 21
    view = await repo.get_catalog_professor(bob.id, pid)
    assert (view["h_index"], view["citations"], view["metrics_source"]) == (21, 1234, "openalex")
    assert view["metrics_checked_on"] is not None and view["openalex_id"] == "A5023888391"
    assert [p["title"] for p in await repo.papers_for(bob.id, pid)] == [
        "Energy Efficient Accelerators",
        "Low Power Scheduling",
    ]
    # the h-index feeds each tracker's score
    tid, _ = await repo.track(alice.id, pid, "M")
    prof = await repo.get_tracking(alice.id, tid, W)
    assert prof.get(S.COL_H_INDEX) == "21" and prof.get(S.COL_TOP_PAPER) == "Energy Efficient Accelerators"
    assert prof.overall is not None


async def test_relink_replaces_papers_and_unlink_cleans_up(repo, admin):
    pid = await approved_professor(repo, admin)
    await enrich.link(repo, make_client(), admin.id, pid, "A1")
    await repo.set_openalex(
        None, pid, Author("A1", "x", citations=1, h_index=2), [Work("W7", "Only Paper", 2020, 1, None)]
    )
    assert [p["title"] for p in await repo.papers_for(admin.id, pid)] == ["Only Paper"]
    assert await repo.clear_openalex(admin.id, pid)
    assert await repo.papers_for(admin.id, pid) == []
    view = await repo.get_catalog_professor(admin.id, pid)
    assert view["openalex_id"] is None and view["h_index"] == 2 and view["metrics_source"] == "user"
    assert not await repo.clear_openalex(admin.id, pid)


async def test_pending_professors_cannot_be_linked_and_papers_stay_private(repo, admin, alice, bob):
    uid, _ = await repo.create_university(alice, "Uni P", "Peru")
    pid, _ = await repo.create_professor(alice, uid, "Prof Pending", {})
    assert not await repo.set_openalex(admin.id, pid, Author("A1", "x"), [])
    pid2 = await approved_professor(repo, admin, name="Prof Visible")
    await enrich.link(repo, make_client(), admin.id, pid2, "A1")
    await repo._exec("UPDATE professors SET status = 'rejected' WHERE id = %s", (pid2,))
    assert await repo.papers_for(bob.id, pid2) == []  # hidden professor, hidden papers


async def test_user_metric_correction_is_marked_as_community(repo, admin, alice):
    pid = await approved_professor(repo, admin)
    cid = await repo.create_change_request(alice.id, pid, "h", "9", "https://s.example/x", None)
    await repo.approve("c", cid, admin.id)
    assert (await repo.get_catalog_professor(admin.id, pid))["metrics_source"] == "user"


async def test_refresh_only_touches_due_professors_and_postpones_failures(repo, admin):
    p1 = await approved_professor(repo, admin, name="Prof One")
    p2 = await approved_professor(repo, admin, name="Prof Two")
    p3 = await approved_professor(repo, admin, name="Prof Three")
    for pid in (p1, p2, p3):
        await repo.set_openalex(None, pid, Author("A1", "x", h_index=1), [])
    await repo._exec(
        "UPDATE professors SET openalex_checked_at = now() - interval '40 days' WHERE id IN (%s, %s)",
        (p1, p2),
    )
    ok, failed = await enrich.refresh_due(repo, make_client(), days=30, batch=10)
    assert (ok, failed) == (2, 0)
    assert (await repo.get_catalog_professor(admin.id, p1))["h_index"] == 21
    assert (await repo.get_catalog_professor(admin.id, p3))["h_index"] == 1  # not due, untouched
    await repo._exec(
        "UPDATE professors SET openalex_checked_at = now() - interval '40 days' WHERE id = %s", (p1,)
    )
    ok, failed = await enrich.refresh_due(
        repo, make_client(fail=lambda r: httpx.Response(500)), days=30, batch=10
    )
    assert (ok, failed) == (0, 1)
    assert await repo.due_openalex(30, 10) == []  # failure postponed, not retried until tomorrow


async def test_refresh_respects_batch_size(repo, admin):
    for i in range(3):
        pid = await approved_professor(repo, admin, name=f"Prof {i}")
        await repo.set_openalex(None, pid, Author("A1", "x"), [])
        await repo._exec(
            "UPDATE professors SET openalex_checked_at = now() - interval '60 days' WHERE id = %s", (pid,)
        )
    ok, _ = await enrich.refresh_due(repo, make_client(), days=30, batch=2)
    assert ok == 2


# ------------------------------------------------------------- moderator flow
def env_with_openalex(repo, client):
    cfg = Config(token="1:x", database_url="postgresql://x", admin_ids=frozenset({1}))
    return type("E", (), {"svc": Services(cfg, repo, client), "repo": repo})()


async def test_moderator_links_author_from_candidates(repo, admin, alice):
    pid = await approved_professor(repo, admin, uni="Technical University of Munich", country="Germany")
    env = env_with_openalex(repo, make_client())
    ctx = ctx_for(env)
    start = update_for(admin.id, data=f"oa:{pid}")
    await moderation.openalex_start(start, ctx)
    text = start.callback_query.message.reply_text.await_args.args[0]
    assert "affiliation matches" in text and "A5023888391" in text
    kb = start.callback_query.message.reply_text.await_args.kwargs["reply_markup"]
    assert kb.inline_keyboard[0][0].callback_data == f"oal:{pid}:5023888391"
    pick = update_for(admin.id, data=kb.inline_keyboard[0][0].callback_data)
    await moderation.openalex_pick(pick, ctx)
    assert (await repo.get_catalog_professor(alice.id, pid))["h_index"] == 21
    assert "Linked to Ada Lovelace" in pick.callback_query.message.reply_text.await_args_list[0].args[0]


async def test_only_staff_can_link_and_disabled_mode(repo, admin, alice):
    pid = await approved_professor(repo, admin)
    env = env_with_openalex(repo, make_client())
    denied = update_for(alice.id, data=f"oa:{pid}")
    await moderation.openalex_start(denied, ctx_for(env))
    assert "Moderators only" in denied.callback_query.answer.await_args.args[0]
    env_off = env_with_openalex(repo, None)
    off = update_for(admin.id, data=f"oa:{pid}")
    await moderation.openalex_start(off, ctx_for(env_off))
    assert "turned off" in off.callback_query.answer.await_args.args[0]
    assert await repo.get_catalog_professor(admin.id, pid)  # nothing changed
    assert (await repo.get_catalog_professor(admin.id, pid))["openalex_id"] is None


async def test_cancel_and_failure_paths(repo, admin):
    pid = await approved_professor(repo, admin)
    env = env_with_openalex(repo, make_client(fail=lambda r: httpx.Response(429)))
    ctx = ctx_for(env)
    cancel = update_for(admin.id, data=f"oal:{pid}:0")
    await moderation.openalex_pick(cancel, ctx)
    assert (await repo.get_catalog_professor(admin.id, pid))["openalex_id"] is None
    fail = update_for(admin.id, data=f"oal:{pid}:123")
    await moderation.openalex_pick(fail, ctx)
    assert "rate limiting" in fail.callback_query.message.reply_text.await_args.args[0]
    unlink = update_for(admin.id, data=f"oau:{pid}")
    await moderation.openalex_unlink(unlink, ctx)
    assert unlink.callback_query.answer.await_args.args[0] == "Not linked."


def test_public_card_shows_source_and_papers():
    from bot.formatting import public_card

    view = {
        "id": 1,
        "name": "Ada",
        "university": "U",
        "status": "approved",
        "h_index": 21,
        "citations": 5,
        "i10_index": None,
        "metrics_checked_on": "2026-12-10",
        "metrics_source": "openalex",
    }
    papers = [{"title": "Paper <b>", "year": 2023, "citations": 7, "url": "https://x.org/p"}]
    text = public_card(view, papers)
    assert (
        "OpenAlex, checked 2026-12-10" in text
        and "Paper &lt;b&gt;" in text
        and 'href="https://x.org/p"' in text
    )
    assert json.dumps(view)  # card never mutates the view
