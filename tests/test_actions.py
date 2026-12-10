from bot import actions
from bot import schema as S
from bot.models import Professor


def prof(**data):
    return Professor("M", 3, {S.COL_NAME: "Dr. A Test", S.COL_UNIVERSITY: "Uni", **data})


def test_contacted_sets_waiting_and_reminder(today):
    c = actions.contacted(prof(), today)
    assert c[S.COL_CONTACTED] == "Yes"
    assert c[S.COL_RESPONSE_STATUS] == "Waiting"
    assert c[S.COL_REMINDER_DATE] == "2026-12-16"
    assert c[S.COL_CONTACT_DATE] == "2026-12-09"
    assert c[S.COL_APP_STATUS] == "Waiting for Reply"


def test_contacted_keeps_first_contact_date(today):
    c = actions.contacted(prof(**{S.COL_CONTACT_DATE: "2026-11-01"}), today)
    assert S.COL_CONTACT_DATE not in c


def test_status_never_moves_backwards(today):
    c = actions.contacted(prof(**{S.COL_APP_STATUS: "Submitted"}), today)
    assert S.COL_APP_STATUS not in c


def test_followup_increments_count(today):
    c = actions.followup(prof(**{S.COL_FOLLOWUP_COUNT: "2"}), today)
    assert c[S.COL_FOLLOWUP_COUNT] == "3"
    assert c[S.COL_LAST_FOLLOWUP] == "2026-12-09"


def test_followup_handles_garbage_count(today):
    assert actions.followup(prof(**{S.COL_FOLLOWUP_COUNT: "x"}), today)[S.COL_FOLLOWUP_COUNT] == "1"


def test_positive_reply_clears_reminder_and_advances(today):
    c = actions.response(prof(**{S.COL_APP_STATUS: "Waiting for Reply"}), today, "pos")
    assert c[S.COL_RESPONSE_STATUS] == "Positive"
    assert c[S.COL_REMINDER_NEEDED] == "No"
    assert c[S.COL_APP_STATUS] == "Preparing Application"


def test_negative_reply_does_not_advance(today):
    c = actions.response(prof(), today, "neg")
    assert S.COL_APP_STATUS not in c


def test_snooze_counts_from_today(today):
    c = actions.snooze(prof(**{S.COL_REMINDER_DATE: "2026-01-01"}), today, 3)
    assert c[S.COL_REMINDER_DATE] == "2026-12-12"


def test_result_accepted_closes(today):
    c = actions.result(prof(), today, "a")
    assert c[S.COL_APP_STATUS] == "Accepted"


def test_run_dispatch(today):
    assert actions.run("pr", prof(), today, "h") == {S.COL_PRIORITY: "High"}
    assert actions.run("se", prof(), today, "y")[S.COL_SELECTED] == "Yes"
    assert actions.run("sz", prof(), today, "7")[S.COL_REMINDER_DATE] == "2026-12-16"


def test_note_appends_with_date(today):
    c = actions.add_note(prof(**{S.COL_NOTES: "first"}), today, "second")
    assert c[S.COL_NOTES] == "first\n[2026-12-09] second"
