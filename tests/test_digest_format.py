from bot import digest as dg
from bot import schema as S
from bot.emailtpl import TEMPLATES
from bot.formatting import button_label, card, chunk, stats
from bot.models import Professor, parse_date


def P(track="M", row=3, **data):
    base = {S.COL_NAME: "Dr. Ada Lovelace", S.COL_UNIVERSITY: "Uni X"}
    return Professor(track, row, {**base, **data})


def test_parse_date_variants():
    assert str(parse_date("2026-12-09")) == "2026-12-09"
    assert str(parse_date("09.12.2026")) == "2026-12-09"
    assert parse_date("") is None
    assert parse_date("garbage") is None


def test_reminder_states(today):
    assert P().reminder_state(today) == "none"
    assert (
        P(**{S.COL_REMINDER_NEEDED: "Yes", S.COL_REMINDER_DATE: "2026-12-08"}).reminder_state(today)
        == "overdue"
    )
    assert (
        P(**{S.COL_REMINDER_NEEDED: "Yes", S.COL_REMINDER_DATE: "2026-12-09"}).reminder_state(today) == "due"
    )
    assert (
        P(**{S.COL_REMINDER_NEEDED: "Yes", S.COL_REMINDER_DATE: "2026-12-20"}).reminder_state(today)
        == "scheduled"
    )
    assert P(**{S.COL_REMINDER_NEEDED: "Yes"}).reminder_state(today) == "scheduled"


def test_digest_sections(today):
    profs = [
        P(row=3, **{S.COL_REMINDER_NEEDED: "Yes", S.COL_REMINDER_DATE: "2026-12-01"}),
        P(row=4, **{S.COL_REMINDER_NEEDED: "Yes", S.COL_REMINDER_DATE: "2026-12-09"}),
        P(row=5, **{S.COL_DEADLINE: "2026-12-20"}),
        P(row=6, **{S.COL_DEADLINE: "2026-12-20", S.COL_SUBMITTED: "Yes"}),
        P(row=7, **{S.COL_CONTACTED: "Yes", S.COL_CONTACT_DATE: "2026-11-20", S.COL_RESPONSE_RECEIVED: "No"}),
        P(row=8, **{S.COL_SELECTED: "Yes", S.COL_CONTACTED: "No"}),
        P(
            row=9,
            **{S.COL_APP_STATUS: "Rejected", S.COL_REMINDER_NEEDED: "Yes", S.COL_REMINDER_DATE: "2026-12-01"},
        ),
    ]
    d = dg.build(profs, today)
    assert [p.tid for p in d.overdue] == [3]
    assert [p.tid for p in d.due_today] == [4]
    assert [p.tid for p, _ in d.deadlines] == [5]  # submitted excluded
    assert [p.tid for p in d.stale] == [7]
    assert [p.tid for p in d.unsent] == [8]
    assert not d.empty
    assert all(p.tid != 9 for p in d.focus())  # closed records ignored


def test_digest_empty(today):
    assert dg.build([P()], today).empty


def test_digest_render_escapes_html(today):
    p = P(**{S.COL_NAME: "<b>Evil</b>", S.COL_REMINDER_NEEDED: "Yes", S.COL_REMINDER_DATE: "2026-12-01"})
    text = dg.render(dg.build([p], today), today)
    assert "<b>Evil</b>" not in text and "&lt;b&gt;Evil" in text


def test_digest_section_cap(today):
    profs = [
        P(row=i + 3, **{S.COL_REMINDER_NEEDED: "Yes", S.COL_REMINDER_DATE: "2026-12-01"}) for i in range(9)
    ]
    text = dg.render(dg.build(profs, today), today)
    assert "and 4 more" in text


def test_card_contains_key_facts_and_escapes(today):
    p = P(
        **{
            S.COL_NAME: "A & B <i>",
            S.COL_EMAIL: "",
            S.COL_PROFILE_URL: "javascript:alert(1)",
            S.COL_SCHOLAR_URL: "https://scholar.example/x",
            S.COL_OVERALL: "7.75",
        }
    )
    text = card(p, today)
    assert "A &amp; B &lt;i&gt;" in text
    assert "Email: missing" in text
    assert "javascript:" not in text  # only http(s) links are rendered
    assert 'href="https://scholar.example/x"' in text
    assert "Score 7.8" in text or "Score 7.7" in text


def test_stats_counts(today):
    profs = [
        P(**{S.COL_CONTACTED: "Yes", S.COL_RESPONSE_STATUS: "Positive", S.COL_RESPONSE_RECEIVED: "Yes"}),
        P(row=4),
    ]
    text = stats(profs, today)
    assert "Professors: 2" in text and "positive 1" in text


def test_chunk_keeps_lines_whole():
    text = "\n".join(f"line {i}" for i in range(2000))
    parts = chunk(text, 500)
    assert all(len(p) <= 520 for p in parts)
    assert "\n".join(parts).replace("\n\n", "\n").count("line") == 2000


def test_button_label_truncates():
    p = P(**{S.COL_NAME: "N" * 100})
    assert len(button_label(p)) <= 48


def test_email_templates_have_subject_and_placeholders():
    p = P(**{S.COL_AREA: "VLSI", S.COL_BEST_PAPER: "Cool Paper"})
    for fn in TEMPLATES.values():
        subject, body = fn(p)
        assert subject and "Dear Professor Lovelace" in body and "[Your name]" in body
    assert "Cool Paper" in TEMPLATES["first"](p)[1]
