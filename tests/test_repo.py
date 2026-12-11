"""Catalog, privacy isolation, moderation and quotas against a real PostgreSQL."""

import pytest

from bot import schema as S
from bot import scoring

from .conftest import approved_professor, make_user

W = scoring.Weights()


async def test_admin_role_from_env(repo, admin):
    assert admin.role == "admin" and admin.is_staff


async def test_staff_additions_are_auto_approved(repo, admin):
    pid = await approved_professor(repo, admin, email="a@x.edu", email_source_url="https://x.edu/ada")
    row = await repo.get_catalog_professor(admin.id, pid)
    assert row["status"] == "approved" and row["email_verified"]


async def test_user_submission_is_pending_and_private_to_creator(repo, alice, bob):
    uid, created = await repo.create_university(alice, "Uni Y", "Spain")
    pid, created_p = await repo.create_professor(alice, uid, "Prof Pending", {"email": "p@y.es"})
    assert created and created_p
    assert [r["name"] for r in await repo.search_professors(alice.id, "pending")] == ["Prof Pending"]
    assert await repo.search_professors(bob.id, "pending") == []
    assert await repo.get_catalog_professor(bob.id, pid) is None
    assert await repo.track(bob.id, pid, "M") is None  # cannot track what you cannot see


async def test_duplicates_are_detected_not_created(repo, admin, alice):
    pid = await approved_professor(repo, admin, name="Dr. Ada Lovelace")
    uid, created = await repo.create_university(alice, "uni x", "germany")  # same university, other casing
    assert not created
    pid2, created2 = await repo.create_professor(alice, uid, "Ada  Lovelace", {})
    assert not created2 and pid2 == pid


async def test_unverified_email_hidden_from_others_but_shown_to_creator(repo, admin, alice, bob):
    uid, _ = await repo.create_university(alice, "Uni Z", "Italy")
    pid, _ = await repo.create_professor(alice, uid, "Prof Mail", {"email": "m@z.it"})
    assert (await repo.get_catalog_professor(alice.id, pid))["email"] == "m@z.it"
    await repo.approve("p", pid, admin.id, drop_email=False)  # approved but no source URL -> not verified
    assert (await repo.get_catalog_professor(bob.id, pid))["email"] is None
    assert (await repo.get_catalog_professor(alice.id, pid))["email"] == "m@z.it"


async def test_email_with_source_is_verified_on_approval(repo, admin, alice, bob):
    uid, _ = await repo.create_university(alice, "Uni Z", "Italy")
    pid, _ = await repo.create_professor(
        alice, uid, "Prof Mail", {"email": "m@z.it", "email_source_url": "https://z.it/prof"}
    )
    reviewed = await repo.approve("p", pid, admin.id)
    assert reviewed.submitter_id == alice.id and reviewed.label == "Prof Mail"
    assert (await repo.get_catalog_professor(bob.id, pid))["email"] == "m@z.it"
    assert (await repo.get_catalog_professor(bob.id, pid))["university_status"] == "approved"


async def test_approve_without_email_drops_it(repo, admin, alice, bob):
    uid, _ = await repo.create_university(alice, "Uni Z", "Italy")
    pid, _ = await repo.create_professor(
        alice, uid, "Prof Mail", {"email": "m@z.it", "email_source_url": "https://z.it/prof"}
    )
    await repo.approve("p", pid, admin.id, drop_email=True)
    assert (await repo.get_catalog_professor(bob.id, pid))["email"] is None
    assert (await repo.get_catalog_professor(alice.id, pid))["email"] is None


async def test_reject_hides_entry_and_reports_submitter(repo, admin, alice, bob):
    uid, _ = await repo.create_university(alice, "Uni Z", "Italy")
    pid, _ = await repo.create_professor(alice, uid, "Spam Prof", {})
    reviewed = await repo.reject("p", pid, admin.id, "Spam")
    assert reviewed.submitter_chat == alice.chat_id and reviewed.note == "Spam"
    assert await repo.search_professors(alice.id, "spam") == []
    assert await repo.reject("p", pid, admin.id) is None  # already reviewed


# ---------------------------------------------------------------- privacy
async def test_trackings_are_isolated_between_users(repo, admin, alice, bob):
    pid = await approved_professor(repo, admin)
    ta, _ = await repo.track(alice.id, pid, "M")
    tb, _ = await repo.track(bob.id, pid, "M")
    await repo.update_tracking(alice.id, ta, {S.COL_NOTES: "alice secret", S.COL_PRIORITY: "High"})
    # Bob cannot read, update or delete Alice's row, even knowing its id
    assert await repo.get_tracking(bob.id, ta, W) is None
    assert await repo.update_tracking(bob.id, ta, {S.COL_NOTES: "hacked"}) is None
    assert not await repo.untrack(bob.id, ta)
    mine = await repo.list_trackings(bob.id, W)
    assert [p.tid for p in mine] == [tb]
    assert "alice secret" not in repr([p.data for p in mine])
    assert (await repo.get_tracking(alice.id, ta, W)).get(S.COL_NOTES) == "alice secret"


async def test_public_view_never_contains_private_fields(repo, admin, alice, bob):
    pid = await approved_professor(repo, admin)
    ta, _ = await repo.track(alice.id, pid, "M")
    await repo.update_tracking(alice.id, ta, {S.COL_NOTES: "alice secret", S.COL_FIT: "9"})
    view = await repo.get_catalog_professor(bob.id, pid)
    assert "alice secret" not in repr(view)
    assert view["tracked"] == []  # bob tracks nothing
    assert (await repo.get_catalog_professor(alice.id, pid))["tracked"][0]["track"] == "M"


async def test_delete_user_removes_private_data_keeps_public_anonymised(repo, admin, alice):
    uid, _ = await repo.create_university(alice, "Uni Q", "Chile")
    pid, _ = await repo.create_professor(alice, uid, "Prof Q", {})
    await repo.approve("p", pid, admin.id)
    tid, _ = await repo.track(alice.id, pid, "M")
    await repo.delete_user(alice.id)
    assert await repo.get_user(alice.id) is None
    assert await repo.get_tracking(alice.id, tid, W) is None
    row = await repo.get_catalog_professor(admin.id, pid)
    assert row["name"] == "Prof Q"
    created_by = await repo._one("SELECT created_by FROM professors WHERE id = %s", (pid,))
    assert created_by["created_by"] is None


async def test_track_is_idempotent_and_per_degree(repo, admin, alice):
    pid = await approved_professor(repo, admin)
    t1, c1 = await repo.track(alice.id, pid, "M")
    t2, c2 = await repo.track(alice.id, pid, "M")
    t3, c3 = await repo.track(alice.id, pid, "D")
    assert (t1, c1, t2, c2) == (t1, True, t1, False) and t3 != t1 and c3


async def test_update_tracking_converts_types_and_rejects_bad_values(repo, admin, alice):
    pid = await approved_professor(repo, admin)
    tid, _ = await repo.track(alice.id, pid, "M")
    await repo.update_tracking(
        alice.id,
        tid,
        {
            S.COL_CONTACTED: "Yes",
            S.COL_CONTACT_DATE: "2026-12-01",
            S.COL_FOLLOWUP_COUNT: "2",
            S.COL_FIT: "8.5",
            S.COL_REMINDER_DATE: "",
        },
    )
    p = await repo.get_tracking(alice.id, tid, W)
    assert p.get(S.COL_CONTACT_DATE) == "2026-12-01" and p.get(S.COL_FOLLOWUP_COUNT) == "2"
    assert p.get(S.COL_FIT) == "8.5" and p.get(S.COL_REMINDER_DATE) == ""
    with pytest.raises(Exception):  # noqa: B017 - check constraint rejects an invalid value
        await repo.update_tracking(alice.id, tid, {S.COL_SELECTED: "Definitely"})


async def test_unknown_columns_are_ignored(repo, admin, alice):
    pid = await approved_professor(repo, admin)
    tid, _ = await repo.track(alice.id, pid, "M")
    assert await repo.update_tracking(alice.id, tid, {S.COL_NAME: "Renamed", S.COL_EMAIL: "x@y.z"}) == []
    assert (await repo.get_catalog_professor(alice.id, pid))["name"] == "Dr. Ada Lovelace"


async def test_scores_and_rank_match_the_workbook(repo, admin, alice):
    pid = await approved_professor(repo, admin, name="Prof One")
    pid2 = await approved_professor(repo, admin, name="Prof Two")
    await repo._exec("UPDATE professors SET h_index = 14 WHERE id = %s", (pid,))
    t1, _ = await repo.track(alice.id, pid, "M")
    t2, _ = await repo.track(alice.id, pid2, "M")
    await repo.update_tracking(
        alice.id, t1, {S.COL_FIT: "8.5", S.COL_PAPER_SCORE: "8", S.COL_RESPONSE_STATUS: "Positive"}
    )
    profs = {p.tid: p for p in await repo.list_trackings(alice.id, W)}
    assert profs[t1].overall == 7.75  # same number the workbook showed for its sample row
    assert profs[t1].get(S.COL_AUTO_PRIORITY) == "Medium" and profs[t1].get(S.COL_RANK) == "1"
    assert profs[t2].overall is None


# ------------------------------------------------------------ change requests
async def test_change_request_flow_applies_after_approval(repo, admin, alice, bob):
    pid = await approved_professor(repo, admin)
    cid = await repo.create_change_request(alice.id, pid, "h", "21", "https://scholar.example/x", None)
    assert (await repo.get_catalog_professor(bob.id, pid))["h_index"] is None  # not applied yet
    item = await repo.queue_item("c", cid)
    assert item.data["field"] == "h" and item.data["professor"] == "Dr. Ada Lovelace"
    reviewed = await repo.approve("c", cid, admin.id)
    assert reviewed.submitter_id == alice.id
    view = await repo.get_catalog_professor(bob.id, pid)
    assert view["h_index"] == 21 and view["metrics_checked_on"] is not None


async def test_email_change_request_needs_source_to_be_verified(repo, admin, alice, bob):
    pid = await approved_professor(repo, admin)
    cid = await repo.create_change_request(alice.id, pid, "email", "new@x.edu", "https://x.edu/ada", None)
    await repo.approve("c", cid, admin.id)
    view = await repo.get_catalog_professor(bob.id, pid)
    assert view["email"] == "new@x.edu" and view["email_verified"]


async def test_report_is_acknowledged_not_applied(repo, admin, alice):
    pid = await approved_professor(repo, admin)
    cid = await repo.create_change_request(alice.id, pid, None, None, None, "Moved to another university")
    item = await repo.queue_item("c", cid)
    assert item.data["field"] is None and "Moved" in item.data["reason"]
    assert await repo.approve("c", cid, admin.id)
    assert await repo.queue_count() == 0


async def test_cannot_file_change_requests_on_invisible_professor(repo, admin, alice, bob):
    uid, _ = await repo.create_university(alice, "Uni P", "Peru")
    pid, _ = await repo.create_professor(alice, uid, "Hidden", {})
    assert await repo.create_change_request(bob.id, pid, "area", "x", None, None) is None


async def test_hide_professor_keeps_private_trackings_working(repo, admin, alice, bob):
    pid = await approved_professor(repo, admin)
    tid, _ = await repo.track(alice.id, pid, "M")
    assert await repo.hide_professor(admin.id, pid, "wrong person")
    assert await repo.search_professors(bob.id, "lovelace") == []
    assert (await repo.get_tracking(alice.id, tid, W)).name == "Dr. Ada Lovelace"


# --------------------------------------------------------------------- queue
async def test_queue_order_and_university_collapsing(repo, admin, alice):
    uid, _ = await repo.create_university(alice, "Uni N", "Norway")
    pid, _ = await repo.create_professor(alice, uid, "Prof N", {})
    assert await repo.queue_count() == 1  # the university rides along with its professor
    item = await repo.next_queue_item()
    assert item.kind == "p" and item.data["university_status"] == "pending"
    await repo.approve("p", pid, admin.id)
    assert await repo.queue_count() == 0 and await repo.next_queue_item() is None


async def test_orphan_university_is_queued(repo, alice):
    await repo.create_university(alice, "Lonely U", "Fiji")
    assert (await repo.next_queue_item()).kind == "u"


# -------------------------------------------------------------------- quotas
async def test_submission_limits(repo, admin, alice):
    assert await repo.submission_block(alice, daily_limit=2, pending_cap=10) is None
    uid, _ = await repo.create_university(alice, "U1", "A")
    await repo.create_professor(alice, uid, "P1", {})
    await repo.create_professor(alice, uid, "P2", {})
    assert "limit" in await repo.submission_block(alice, daily_limit=3, pending_cap=10)
    assert "waiting for review" in await repo.submission_block(alice, daily_limit=50, pending_cap=3)
    assert await repo.submission_block(admin, daily_limit=0, pending_cap=0) is None  # staff exempt


# --------------------------------------------------------------------- roles
async def test_role_management_rules(repo, admin, alice, bob):
    assert await repo.set_role(admin.id, alice.id, "moderator")
    assert (await repo.get_user(alice.id)).is_staff
    assert not await repo.set_role(alice.id, admin.id, "user")  # admins from env cannot be demoted
    assert await repo.set_banned(admin.id, bob.id, True, "abuse")
    assert (await repo.get_user(bob.id)).banned
    assert not await repo.set_banned(admin.id, admin.id, True)
    assert [u.id for u in await repo.staff()] == [admin.id, alice.id]
    assert (await repo.find_user("@alice")).id == alice.id and (await repo.find_user("3")).id == bob.id


async def test_search_escapes_wildcards(repo, admin):
    await approved_professor(repo, admin, name="Prof Percent")
    assert await repo.search_professors(admin.id, "%") == []
    assert await repo.search_professors(admin.id, "_") == []
    assert len(await repo.search_professors(admin.id, "percent germany")) == 1


async def test_make_user_helper(repo):
    u = await make_user(repo, 99, "z")
    assert u.consented and u.role == "user"
