"""/fetch, the prefilled /add flow and the moderator page check."""

from types import SimpleNamespace
from urllib.parse import urlsplit

from bot import schema as S
from bot import scoring
from bot.config import Config
from bot.handlers import add as add_h
from bot.handlers import fetch, moderation
from bot.pagefetch import FetchedPage, FetchError
from bot.services import Services

from .conftest import approved_professor
from .test_handlers import ctx_for, last_text, update_for

W = scoring.Weights()
PAGE = """<html><head><title>Dr. Grace Hopper | Uni N</title></head><body><h1>Grace Hopper</h1>
<p>Professor of Computer Engineering</p><h2>Research Interests</h2><ul><li>Compilers</li><li>Embedded systems</li></ul>
<a href="mailto:grace@navy.edu">Email</a><a href="https://scholar.google.com/citations?user=g1">Scholar</a></body></html>"""


class FakeFetcher:
    def __init__(self, html=PAGE, error=None):
        self.html, self.error, self.calls = html, error, []

    async def fetch(self, url):
        self.calls.append(url)
        if self.error:
            raise FetchError(self.error)
        return FetchedPage(url, self.html)


def env_with(repo, fetcher, **cfg):
    config = Config(token="1:x", database_url="postgresql://x", admin_ids=frozenset({1}), **cfg)
    return SimpleNamespace(svc=Services(config, repo, None, fetcher), repo=repo)


async def test_fetch_shows_findings_and_offers_prefill(repo, alice):
    ff = FakeFetcher()
    env = env_with(repo, ff)
    ctx = ctx_for(env, ["https://www.navy.edu/grace"])
    upd = update_for(alice.id)
    await fetch.fetch_cmd(upd, ctx)
    texts = [c.args[0] for c in upd.effective_message.reply_text.await_args_list]
    assert "Grace Hopper" in texts[-1] and "grace@navy.edu" in texts[-1] and "Compilers" in texts[-1]
    kb = upd.effective_message.reply_text.await_args.kwargs["reply_markup"]
    assert kb.inline_keyboard[0][0].callback_data == "fa:go"
    assert ff.calls == ["https://www.navy.edu/grace"] and "fetched" in ctx.user_data


async def test_fetch_errors_and_switches(repo, alice):
    env = env_with(repo, FakeFetcher(error="That page was not found."))
    upd = update_for(alice.id)
    await fetch.fetch_cmd(upd, ctx_for(env, ["https://www.navy.edu/x"]))
    assert "not found" in last_text(upd)
    bad = update_for(alice.id)
    await fetch.fetch_cmd(bad, ctx_for(env, ["javascript:alert(1)"]))
    assert "http and https" in last_text(bad)
    nothing = update_for(alice.id)
    await fetch.fetch_cmd(nothing, ctx_for(env_with(repo, FakeFetcher("<html></html>")), ["https://x.org/p"]))
    assert "could not find" in last_text(nothing)
    off = update_for(alice.id)
    await fetch.fetch_cmd(off, ctx_for(env_with(repo, None), ["https://x.org/p"]))
    assert "turned off" in last_text(off)
    usage = update_for(alice.id)
    await fetch.fetch_cmd(usage, ctx_for(env))
    assert "Usage" in last_text(usage)


async def test_fetch_is_rate_limited_per_user(repo, alice, bob):
    ff = FakeFetcher()
    env = env_with(repo, ff, pagefetch_per_hour=2)
    for _ in range(2):
        await fetch.fetch_cmd(update_for(alice.id), ctx_for(env, ["https://x.org/p"]))
    limited = update_for(alice.id)
    await fetch.fetch_cmd(limited, ctx_for(env, ["https://x.org/p"]))
    assert "several pages recently" in last_text(limited) and len(ff.calls) == 2
    await fetch.fetch_cmd(update_for(bob.id), ctx_for(env, ["https://x.org/p"]))  # others unaffected
    assert len(ff.calls) == 3


async def test_prefilled_add_asks_only_what_the_page_did_not_say(repo, alice):
    env = env_with(repo, FakeFetcher())
    ctx = ctx_for(env, ["https://www.navy.edu/grace"])
    await fetch.fetch_cmd(update_for(alice.id), ctx)
    assert await add_h.start_prefilled(update_for(alice.id, data="fa:go"), ctx) == add_h.TRACK
    await add_h.got_track(update_for(alice.id, data="addt:D"), ctx)
    assert await add_h.got_uni(update_for(alice.id, text="Navy Tech"), ctx) == add_h.COUNTRY
    # name comes from the page, so the next question is the field
    assert await add_h.got_country(update_for(alice.id, text="USA"), ctx) == add_h.FIELD
    # area, profile link and email (with its source) are known, so it finishes right after the field
    assert await add_h.got_field(update_for(alice.id, data="addf:both"), ctx) == -1  # ConversationHandler.END
    prof = (await repo.list_trackings(alice.id, W))[0]
    assert prof.name == "Grace Hopper" and prof.track == "D" and prof.get(S.COL_EMAIL) == "grace@navy.edu"
    assert prof.get(S.COL_AREA) == "Compilers, Embedded systems" and prof.get(S.COL_TITLE) == "Professor"
    assert urlsplit(prof.get(S.COL_SCHOLAR_URL)).hostname == "scholar.google.com"
    row = await repo._one(
        "SELECT email_source_url, email_verified, status FROM professors WHERE id = %s", (prof.pid,)
    )
    assert row["email_source_url"] == "https://www.navy.edu/grace" and not row["email_verified"]
    assert row["status"] == "pending"  # still goes through review


async def test_prefill_without_a_fetch_is_refused(repo, alice):
    upd = update_for(alice.id, data="fa:go")
    assert await add_h.start_prefilled(upd, ctx_for(env_with(repo, FakeFetcher()))) == -1
    assert "Use /fetch" in upd.callback_query.answer.await_args.args[0]


async def test_moderator_page_check_reports_what_the_page_says(repo, admin, alice):
    uid, _ = await repo.create_university(alice, "Uni N", "USA")
    pid, _ = await repo.create_professor(
        alice,
        uid,
        "Grace Hopper",
        {"email": "grace@navy.edu", "email_source_url": "https://www.navy.edu/grace"},
    )
    ctx = ctx_for(env_with(repo, FakeFetcher()))
    ok = update_for(admin.id, data=f"qv:{pid}")
    await moderation.check_page_cb(ok, ctx)
    text = last_text(ok)
    assert "Name on the page: yes" in text and "on the page: yes" in text and "Professor" in text
    wrong = update_for(admin.id, data=f"qv:{pid}")
    await moderation.check_page_cb(
        wrong, ctx_for(env_with(repo, FakeFetcher("<html><p>Someone Else</p></html>")))
    )
    assert "Name on the page: NOT found" in last_text(wrong) and "NOT found" in last_text(wrong)
    blocked = update_for(alice.id, data=f"qv:{pid}")
    await moderation.check_page_cb(blocked, ctx)  # regular users cannot use it
    assert "Moderators only" in blocked.callback_query.answer.await_args.args[0]


async def test_page_check_without_link_and_after_fetch_failure(repo, admin, alice):
    uid, _ = await repo.create_university(alice, "Uni N", "USA")
    pid, _ = await repo.create_professor(alice, uid, "No Link", {})
    upd = update_for(admin.id, data=f"qv:{pid}")
    await moderation.check_page_cb(upd, ctx_for(env_with(repo, FakeFetcher())))
    assert "No link" in upd.callback_query.answer.await_args.args[0]
    pid2 = await approved_professor(repo, admin, name="With Link", profile_url="https://x.edu/p")
    del pid2
    pid3, _ = await repo.create_professor(alice, uid, "Has Link", {"profile_url": "https://x.edu/p"})
    err = update_for(admin.id, data=f"qv:{pid3}")
    await moderation.check_page_cb(
        err, ctx_for(env_with(repo, FakeFetcher(error="That page was not found.")))
    )
    assert "not found" in last_text(err)
