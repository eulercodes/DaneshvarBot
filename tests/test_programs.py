"""v0.5.0: the shared programs catalog and deadlines."""

import re
from datetime import UTC, date, datetime
from types import SimpleNamespace

import pytest

from bot import digest as dg
from bot import ical, scoring
from bot import schema as S
from bot import validation as V
from bot.config import Config
from bot.formatting import card, program_card
from bot.handlers import card as card_h
from bot.handlers import moderation, programs
from bot.services import Services

from .conftest import approved_professor
from .test_handlers import ctx_for, last_text, update_for

W = scoring.Weights()
TODAY = date(2026, 12, 9)


def env_for(repo, today=TODAY, **cfg):
    config = Config(token="1:x", database_url="postgresql://x", admin_ids=frozenset({1}), **cfg)
    svc = Services(config, repo)
    svc.today_for = lambda user: today
    return SimpleNamespace(svc=svc, repo=repo)


async def program(repo, staff, uni_id, name="MSc Electrical Engineering", track="M", **fields):
    fields.setdefault("intake", "Fall 2027")
    gid, _ = await repo.create_program(staff, uni_id, track, name, fields)
    return gid


async def setup(repo, admin, **prof):
    pid = await approved_professor(
        repo, admin, uni="Technical University of Munich", country="Germany", **prof
    )
    view = await repo.get_catalog_professor(admin.id, pid)
    return pid, view["university_id"]


# ------------------------------------------------------------------ repo
async def test_staff_programs_are_public_and_user_programs_are_pending(repo, admin, alice, bob):
    pid, uni = await setup(repo, admin)
    g_staff = await program(repo, admin, uni, deadline="2027-01-15", deadline_source_url="https://x.edu/d")
    g_user, created = await repo.create_program(
        alice, uni, "D", "PhD Computer Engineering", {"intake": "Fall 2027"}
    )
    assert created
    assert [g["id"] for g in await repo.search_programs(bob.id, "munich")] == [
        g_staff
    ]  # pending one is private
    assert {g["id"] for g in await repo.search_programs(alice.id, "munich")} == {g_staff, g_user}
    assert (
        await repo.get_program(bob.id, g_user) is None and (await repo.get_program(alice.id, g_user))["mine"]
    )
    assert [g["id"] for g in await repo.programs_of(bob.id, uni, "M")] == [g_staff]
    assert await repo.search_programs(bob.id, "munich", track="D") == []


async def test_duplicate_programs_resolve_to_the_existing_one(repo, admin, alice):
    _, uni = await setup(repo, admin)
    g1 = await program(repo, admin, uni)
    g2, created = await repo.create_program(
        alice, uni, "M", "  msc  electrical engineering ", {"intake": "fall 2027"}
    )
    assert not created and g2 == g1
    g3, created3 = await repo.create_program(
        alice, uni, "M", "MSc Electrical Engineering", {"intake": "Fall 2028"}
    )
    assert created3 and g3 != g1  # a different intake is a different entry
    with pytest.raises(ValueError):
        await repo.create_program(alice, uni, "X", "Bad", {})


async def test_search_escapes_wildcards_and_tokens(repo, admin):
    _, uni = await setup(repo, admin)
    await program(repo, admin, uni)
    assert await repo.search_programs(admin.id, "%") == []
    assert len(await repo.search_programs(admin.id, "electrical germany")) == 1
    assert await repo.search_programs(admin.id, "") == []


async def test_deadline_comes_from_the_program_and_your_own_overrides_it(repo, admin, alice):
    pid, uni = await setup(repo, admin)
    gid = await program(repo, admin, uni, deadline="2027-01-15", deadline_source_url="https://x.edu/d")
    tid, _ = await repo.track(alice.id, pid, "M")
    assert (await repo.get_tracking(alice.id, tid, W)).get(S.COL_DEADLINE) == ""
    assert await repo.link_program(alice.id, tid, gid)
    prof = await repo.get_tracking(alice.id, tid, W)
    assert prof.get(S.COL_DEADLINE) == "2027-01-15" and prof.get(S.COL_DEADLINE_SOURCE) == "program"
    assert (
        prof.gid == gid
        and prof.uid == uni
        and "MSc Electrical Engineering (Fall 2027)" in prof.get(S.COL_PROGRAM)
    )
    await repo.update_tracking(alice.id, tid, {S.COL_DEADLINE: "2027-02-01"})
    mine = await repo.get_tracking(alice.id, tid, W)
    assert mine.get(S.COL_DEADLINE) == "2027-02-01" and mine.get(S.COL_DEADLINE_SOURCE) == "you"
    await repo.update_tracking(alice.id, tid, {S.COL_DEADLINE: ""})
    assert (await repo.get_tracking(alice.id, tid, W)).get(S.COL_DEADLINE) == "2027-01-15"


async def test_shared_deadline_reaches_digest_calendar_and_deadlines_list(repo, admin, alice):
    pid, uni = await setup(repo, admin)
    gid = await program(repo, admin, uni, deadline="2026-12-20", deadline_source_url="https://x.edu/d")
    tid, _ = await repo.track(alice.id, pid, "M")
    await repo.link_program(alice.id, tid, gid)
    profs = await repo.list_trackings(alice.id, W)
    d = dg.build(profs, TODAY)
    assert [(p.tid, days) for p, days in d.deadlines] == [(tid, 11)]
    text, count = ical.build_ics(profs, TODAY, datetime(2026, 12, 9, tzinfo=UTC))
    assert count == 1 and "DTSTART;VALUE=DATE:20261220" in text
    assert "from the program" in card(profs[0], TODAY)
    # when the program's deadline is corrected, every tracker follows
    await repo._exec("UPDATE programs SET deadline = '2026-12-28' WHERE id = %s", (gid,))
    assert (await repo.get_tracking(alice.id, tid, W)).get(S.COL_DEADLINE) == "2026-12-28"


async def test_link_rules_same_university_same_degree_and_visibility(repo, admin, alice, bob):
    pid, uni = await setup(repo, admin)
    other_pid = await approved_professor(
        repo, admin, name="Prof Far", uni="Other University", country="Spain"
    )
    other_uni = (await repo.get_catalog_professor(admin.id, other_pid))["university_id"]
    here = await program(repo, admin, uni)
    phd_here = await program(repo, admin, uni, "PhD EE", track="D")
    elsewhere = await program(repo, admin, other_uni, "MSc EE")
    tid, _ = await repo.track(alice.id, pid, "M")
    assert not await repo.link_program(alice.id, tid, phd_here)  # wrong degree
    assert not await repo.link_program(alice.id, tid, elsewhere)  # other university
    assert not await repo.link_program(alice.id, 999999, here)  # not a tracking
    assert await repo.link_program(alice.id, tid, here)
    # bob cannot link or unlink alice's tracking, nor link a program he cannot see
    assert not await repo.link_program(bob.id, tid, here)
    assert (await repo.get_tracking(alice.id, tid, W)).gid == here
    pending, _ = await repo.create_program(alice, uni, "M", "Secret Program", {})
    btid, _ = await repo.track(bob.id, pid, "M")
    assert not await repo.link_program(bob.id, btid, pending)
    assert (
        await repo.link_program(alice.id, tid, None)
        and (await repo.get_tracking(alice.id, tid, W)).gid is None
    )


async def test_rejected_program_stops_providing_a_deadline(repo, admin, alice):
    pid, uni = await setup(repo, admin)
    gid = await program(repo, admin, uni, deadline="2027-01-15", deadline_source_url="https://x.edu/d")
    tid, _ = await repo.track(alice.id, pid, "M")
    await repo.link_program(alice.id, tid, gid)
    assert await repo.hide_program(admin.id, gid, "wrong")
    prof = await repo.get_tracking(alice.id, tid, W)
    assert prof.get(S.COL_DEADLINE) == "" and prof.get(S.COL_PROGRAM) == ""


# ------------------------------------------------------------- moderation
async def test_program_review_queue_and_notification(repo, admin, alice, bob):
    _, uni = await setup(repo, admin)
    gid, _ = await repo.create_program(
        alice,
        uni,
        "M",
        "MSc New",
        {"intake": "Fall 2027", "deadline": "2027-01-15", "deadline_source_url": "https://x.edu/d"},
    )
    assert await repo.queue_count() == 1
    item = await repo.next_queue_item()
    assert item.kind == "g" and item.data["name"] == "MSc New"
    text = moderation.render_item(item, 1)
    assert "New program" in text and "2027-01-15" in text and "MSc New" in text
    assert moderation.item_keyboard(item).inline_keyboard[0][0].callback_data == f"q:g:{gid}:ok"
    reviewed = await repo.approve("g", gid, admin.id)
    assert reviewed.submitter_id == alice.id and (await repo.get_program(bob.id, gid))["status"] == "approved"
    assert await repo.queue_count() == 0 and await repo.approve("g", gid, admin.id) is None


async def test_approving_a_program_approves_its_new_university(repo, admin, alice, bob):
    uid, _ = await repo.create_university(alice, "Brand New U", "Chile")
    gid, _ = await repo.create_program(alice, uid, "M", "MSc X", {})
    assert await repo.queue_count() == 1  # the university rides along with its program
    await repo.approve("g", gid, admin.id)
    assert any(u["id"] == uid for u in await repo.search_universities(bob.id, "brand"))


async def test_reject_program_with_reason(repo, admin, alice, bob):
    _, uni = await setup(repo, admin)
    gid, _ = await repo.create_program(alice, uni, "M", "Fake Program", {})
    reviewed = await repo.reject("g", gid, admin.id, "spam")
    assert reviewed.submitter_chat == alice.chat_id and await repo.get_program(alice.id, gid) is None


async def test_deadline_correction_needs_review_and_applies_with_source(repo, admin, alice, bob):
    _, uni = await setup(repo, admin)
    gid = await program(repo, admin, uni, deadline="2027-01-15", deadline_source_url="https://x.edu/old")
    cid = await repo.create_program_change(alice.id, gid, "deadline", "2027-02-01", "https://x.edu/new", None)
    assert (await repo.get_program(bob.id, gid))["deadline"] == date(2027, 1, 15)  # unchanged until approved
    item = await repo.queue_item("c", cid)
    assert item.data["entity"] == "program" and item.data["old_value"] == "2027-01-15"
    assert item.data["subject"].startswith("MSc Electrical Engineering")
    text = moderation.render_item(item, 1)
    assert "Application deadline" in text and "2027-02-01" in text and "2027-01-15" in text
    await repo.approve("c", cid, admin.id)
    view = await repo.get_program(bob.id, gid)
    assert view["deadline"] == date(2027, 2, 1) and view["deadline_source_url"] == "https://x.edu/new"
    assert view["reviewed_by"] == admin.id


async def test_other_program_corrections_and_clearing(repo, admin, alice):
    _, uni = await setup(repo, admin)
    gid = await program(repo, admin, uni, language_test="IELTS 6.0")
    cid = await repo.create_program_change(alice.id, gid, "language", "IELTS 6.5", None, None)
    await repo.approve("c", cid, admin.id)
    assert (await repo.get_program(alice.id, gid))["language_test"] == "IELTS 6.5"
    cid2 = await repo.create_program_change(alice.id, gid, "language", "", None, None)
    await repo.approve("c", cid2, admin.id)
    assert (await repo.get_program(alice.id, gid))["language_test"] is None


async def test_program_reports_can_hide_the_program(repo, admin, alice):
    _, uni = await setup(repo, admin)
    gid = await program(repo, admin, uni)
    cid = await repo.create_program_change(alice.id, gid, None, None, None, "This program was discontinued")
    item = await repo.queue_item("c", cid)
    assert item.data["field"] is None and "discontinued" in moderation.render_item(item, 1)
    ctx = ctx_for(env_for(repo))
    await moderation.queue_cb(update_for(admin.id, data=f"q:c:{cid}:hide"), ctx)
    assert await repo.get_program(alice.id, gid) is None


async def test_cannot_change_a_program_you_cannot_see_and_bad_codes(repo, admin, alice, bob):
    _, uni = await setup(repo, admin)
    pending, _ = await repo.create_program(alice, uni, "M", "Private Draft", {})
    assert await repo.create_program_change(bob.id, pending, "intake", "x", None, None) is None
    with pytest.raises(ValueError):
        await repo.create_program_change(alice.id, pending, "nonsense", "x", None, None)


async def test_change_to_a_hidden_program_is_rejected_not_applied(repo, admin, alice):
    _, uni = await setup(repo, admin)
    gid = await program(repo, admin, uni)
    cid = await repo.create_program_change(alice.id, gid, "intake", "Fall 2030", None, None)
    await repo.hide_program(admin.id, gid)
    reviewed = await repo.approve("c", cid, admin.id)
    assert "no longer" in reviewed.note


async def test_program_submissions_count_against_the_limits(repo, alice):
    uid, _ = await repo.create_university(alice, "Quota U", "Peru")
    for i in range(3):
        await repo.create_program(alice, uid, "M", f"Program {i}", {})
    assert "waiting for review" in await repo.submission_block(alice, daily_limit=50, pending_cap=4)


# ------------------------------------------------------------------ views
def test_validators_for_programs():
    assert V.iso_date(date.today().isoformat()) == date.today().isoformat()
    for bad in ("", "tomorrow", "2000-01-01", "2099-01-01", "15/01/2027x"):
        with pytest.raises(ValueError):
            V.iso_date(bad)
    assert V.editable_for("program") is V.PROGRAM_EDITABLE and V.editable_for("professor") is V.EDITABLE
    assert V.PROGRAM_EDITABLE["deadline"][3] is True  # deadlines always need a source


def test_program_card_shows_deadline_source_and_escapes():
    view = {
        "name": "MSc <b>EE</b>",
        "track": "M",
        "intake": "Fall 2027",
        "university": "U & Co",
        "country": "DE",
        "deadline": date(2026, 12, 20),
        "deadline_source_url": "https://x.edu/d",
        "url": "https://x.edu/p",
        "language_test": "IELTS 6.5",
        "requirements": "GPA",
        "tuition": None,
        "funding_info": "Fully funded",
        "status": "approved",
        "reviewed_at": datetime(2026, 12, 1, tzinfo=UTC),
    }
    text = program_card(view, TODAY)
    assert "MSc &lt;b&gt;EE&lt;/b&gt;" in text and "U &amp; Co" in text and "11d left" in text
    assert (
        'href="https://x.edu/d"' in text
        and "Last verified 2026-12-01" in text
        and "Funding: Fully funded" in text
    )
    late = program_card({**view, "deadline": date(2026, 12, 1)}, TODAY)
    assert "passed 8d ago, a correction is welcome" in late
    none = program_card({**view, "deadline": None, "status": "pending"}, TODAY)
    assert "not listed yet" in none and "Waiting for moderator review" in none


# --------------------------------------------------------------- handlers
async def test_programs_command_search_and_view(repo, admin, alice):
    _, uni = await setup(repo, admin)
    gid = await program(repo, admin, uni, deadline="2027-01-15", deadline_source_url="https://x.edu/d")
    ctx = ctx_for(env_for(repo), ["munich"])
    upd = update_for(alice.id)
    await programs.programs_cmd(upd, ctx)
    kb = upd.effective_message.reply_text.await_args.kwargs["reply_markup"]
    assert kb.inline_keyboard[0][0].callback_data == f"g:{gid}"
    none = update_for(alice.id)
    await programs.programs_cmd(none, ctx_for(env_for(repo), ["zzzz"]))
    assert "No program matches" in last_text(none)
    usage = update_for(alice.id)
    await programs.programs_cmd(usage, ctx_for(env_for(repo)))
    assert "Usage" in last_text(usage)
    view = update_for(alice.id, data=f"g:{gid}")
    await programs.program_cb(view, ctx)
    text = last_text(view)
    assert "MSc Electrical Engineering" in text and "2027-01-15" in text
    kb2 = view.callback_query.message.reply_text.await_args.kwargs["reply_markup"]
    assert [b.callback_data for b in kb2.inline_keyboard[0]] == [f"ge:{gid}", f"gr:{gid}"]
    gone = update_for(alice.id, data="g:999999")
    await programs.program_cb(gone, ctx)
    assert "not available" in gone.callback_query.answer.await_args.args[0]


async def test_program_menu_and_linking_from_the_card(repo, admin, alice, bob):
    pid, uni = await setup(repo, admin)
    gid = await program(repo, admin, uni, deadline="2027-01-15", deadline_source_url="https://x.edu/d")
    tid, _ = await repo.track(alice.id, pid, "M")
    ctx = ctx_for(env_for(repo))
    menu = update_for(alice.id, data=f"m:prog:{tid}")
    await card_h.menu_cb(menu, ctx)
    kb = menu.callback_query.edit_message_reply_markup.await_args.args[0]
    data = [b.callback_data for row in kb.inline_keyboard for b in row]
    assert f"pl:{tid}:{gid}" in data and f"pa:{tid}" in data and f"pl:{tid}:0" not in data
    link = update_for(alice.id, data=f"pl:{tid}:{gid}")
    await programs.link_cb(link, ctx)
    assert "from the program" in link.callback_query.edit_message_text.await_args.args[0]
    after = update_for(alice.id, data=f"m:prog:{tid}")
    await card_h.menu_cb(after, ctx)
    data2 = [
        b.callback_data
        for row in after.callback_query.edit_message_reply_markup.await_args.args[0].inline_keyboard
        for b in row
    ]
    assert f"pl:{tid}:0" in data2
    attack = update_for(bob.id, data=f"pl:{tid}:0")
    await programs.link_cb(attack, ctx)  # bob cannot unlink alice's program
    assert (await repo.get_tracking(alice.id, tid, W)).gid == gid
    assert "does not fit" in attack.callback_query.answer.await_args.args[0]
    unlink = update_for(alice.id, data=f"pl:{tid}:0")
    await programs.link_cb(unlink, ctx)
    assert (await repo.get_tracking(alice.id, tid, W)).gid is None


async def test_add_program_from_a_professor_card_links_it(repo, admin, alice):
    pid, uni = await setup(repo, admin)
    tid, _ = await repo.track(alice.id, pid, "M")
    env = env_for(repo, mod_chat_id=-1)
    ctx = ctx_for(env)
    assert await programs.start_from_card(update_for(alice.id, data=f"pa:{tid}"), ctx) == programs.NAME
    assert (
        await programs.got_name(update_for(alice.id, text="MSc Electrical Engineering"), ctx)
        == programs.INTAKE
    )
    assert await programs.got_intake(update_for(alice.id, text="Fall 2027"), ctx) == programs.DEADLINE
    assert (
        await programs.got_deadline(update_for(alice.id, text="soon"), ctx) == programs.DEADLINE
    )  # rejected
    future = date.today().replace(year=date.today().year + 1).isoformat()
    assert await programs.got_deadline(update_for(alice.id, text=future), ctx) == programs.SOURCE
    assert await programs.got_source(update_for(alice.id, text="not a link ::"), ctx) == programs.SOURCE
    assert (
        await programs.got_source(update_for(alice.id, text="https://tum.example.edu/d"), ctx) == programs.URL
    )
    assert await programs.skip_url(update_for(alice.id), ctx) == programs.LANG
    assert await programs.got_lang(update_for(alice.id, text="IELTS 6.5"), ctx) == programs.NOTES
    await programs.got_notes(update_for(alice.id, text="GPA 3.0, two references"), ctx)
    prof = await repo.get_tracking(alice.id, tid, W)
    assert prof.gid is not None and prof.get(S.COL_DEADLINE) == future
    g = await repo.get_program(alice.id, prof.gid)
    assert (
        g["status"] == "pending" and g["language_test"] == "IELTS 6.5" and g["requirements"].startswith("GPA")
    )
    assert await repo.queue_count() == 1
    ctx.bot.send_message.assert_awaited()  # moderators pinged


async def test_add_program_by_command_needs_a_known_university_and_can_drop_the_deadline(repo, admin, alice):
    _, uni = await setup(repo, admin)
    ctx = ctx_for(env_for(repo))
    assert await programs.start_add(update_for(alice.id), ctx) == programs.UNI
    unknown = update_for(alice.id, text="Atlantis Polytechnic")
    assert await programs.got_uni(unknown, ctx) == -1
    assert "Add a professor from it first" in last_text(unknown)
    await programs.start_add(update_for(alice.id), ctx)
    assert await programs.got_uni(update_for(alice.id, text="munich"), ctx) == programs.UNI_PICK
    await programs.pick_uni(update_for(alice.id, data=f"pgu:{uni}"), ctx)
    assert (
        await programs.got_name(update_for(alice.id, text="PhD Computer Engineering"), ctx) == programs.TRACK
    )
    await programs.got_track(update_for(alice.id, data="pgt:D"), ctx)
    await programs.skip_intake(update_for(alice.id), ctx)
    future = date.today().replace(year=date.today().year + 1).isoformat()
    await programs.got_deadline(update_for(alice.id, text=future), ctx)
    await programs.skip_source(update_for(alice.id), ctx)  # no source: the deadline is dropped, not guessed
    await programs.skip_url(update_for(alice.id), ctx)
    await programs.skip_lang(update_for(alice.id), ctx)
    await programs.skip_notes(update_for(alice.id), ctx)
    g = (await repo.search_programs(alice.id, "phd computer"))[0]
    assert g["track"] == "D" and g["deadline"] is None and g["status"] == "pending"


async def test_program_correction_conversation(repo, admin, alice):
    _, uni = await setup(repo, admin)
    gid = await program(repo, admin, uni, deadline="2027-01-15", deadline_source_url="https://x.edu/old")
    ctx = ctx_for(env_for(repo))
    assert await programs.start_edit(update_for(alice.id, data=f"ge:{gid}"), ctx) == programs.P_PICK
    await programs.pick_field(update_for(alice.id, data="gf:deadline"), ctx)
    assert await programs.got_value(update_for(alice.id, text="next week"), ctx) == programs.P_VALUE
    future = date.today().replace(year=date.today().year + 1).isoformat()
    assert await programs.got_value(update_for(alice.id, text=future), ctx) == programs.P_SOURCE
    await programs.got_source_edit(update_for(alice.id, text="https://x.edu/new"), ctx)
    item = await repo.next_queue_item()
    assert item.kind == "c" and item.data["field"] == "deadline" and item.data["new_value"] == future
    # a plain field needs no source and goes straight to review
    await programs.start_edit(update_for(alice.id, data=f"ge:{gid}"), ctx)
    await programs.pick_field(update_for(alice.id, data="gf:funding"), ctx)
    await programs.got_value(update_for(alice.id, text="Fully funded for admitted students"), ctx)
    assert await repo.queue_count() == 2


async def test_program_report_conversation(repo, admin, alice):
    _, uni = await setup(repo, admin)
    gid = await program(repo, admin, uni)
    ctx = ctx_for(env_for(repo))
    assert await programs.start_report(update_for(alice.id, data=f"gr:{gid}"), ctx) == programs.P_REASON
    assert await programs.got_reason(update_for(alice.id, text="no"), ctx) == programs.P_REASON
    await programs.got_reason(update_for(alice.id, text="This program no longer exists"), ctx)
    item = await repo.next_queue_item()
    assert item.data["field"] is None and "no longer exists" in item.data["reason"]


def test_conversation_buttons_are_routed():
    from telegram.ext import CallbackQueryHandler, ConversationHandler

    from bot.app import build_application

    app = build_application(Config(token="1:x", database_url="postgresql://x", admin_ids=frozenset({1})))
    patterns = []
    for hs in app.handlers.values():
        for h in hs:
            if isinstance(h, CallbackQueryHandler):
                patterns.append(h.pattern)
            if isinstance(h, ConversationHandler):
                patterns += [e.pattern for e in h.entry_points if isinstance(e, CallbackQueryHandler)]
                for state in h.states.values():
                    patterns += [x.pattern for x in state if isinstance(x, CallbackQueryHandler)]
    for data in (
        "g:5",
        "pl:1:2",
        "pl:1:0",
        "pa:9",
        "pgu:5",
        "pgt:M",
        "pgt:D",
        "ge:5",
        "gr:5",
        "gf:deadline",
        "q:g:4:ok",
        "q:g:4:no",
        "qr:g:4:dup",
        "qb:g:4",
        "q:c:4:hide",
    ):
        assert any(isinstance(p, re.Pattern) and p.match(data) for p in patterns), f"unrouted: {data}"


async def test_program_names_are_not_treated_like_person_names(repo, admin):
    _, uni = await setup(repo, admin)
    gid, _ = await repo.create_program(admin, uni, "D", "PhD Computer Engineering", {"intake": "Fall 2027"})
    assert [g["id"] for g in await repo.search_programs(admin.id, "phd")] == [gid]  # "phd" is not dropped
    gid2, created = await repo.create_program(
        admin, uni, "D", "  phd   computer engineering", {"intake": "fall 2027"}
    )
    assert not created and gid2 == gid
