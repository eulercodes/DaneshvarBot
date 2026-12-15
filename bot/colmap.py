"""Mapping between workbook-style column names and database columns.

The status logic (actions, digest, scoring, formatting, import/export) speaks in the
original column names, so a tracked professor is presented as a flat ``{column: text}`` dict
and changes are written back through this mapping. Only the private tracking columns are
writable here; public catalog data changes only through moderation.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from . import schema as S
from .models import parse_date

# column name -> (database column, kind). Kinds: text (nullable), ntext (not null), date, int, num
PRIVATE: dict[str, tuple[str, str]] = {
    S.COL_SELECTED: ("selected", "ntext"),
    S.COL_PRIORITY: ("priority", "ntext"),
    S.COL_FIT: ("fit_score", "num"),
    S.COL_PAPER_SCORE: ("paper_score", "num"),
    S.COL_BEST_PAPER: ("best_paper", "text"),
    S.COL_CONTACTED: ("contacted", "ntext"),
    S.COL_CONTACT_DATE: ("contact_date", "date"),
    S.COL_CONTACT_METHOD: ("contact_method", "text"),
    S.COL_RESPONSE_RECEIVED: ("response_received", "ntext"),
    S.COL_RESPONSE_DATE: ("response_date", "date"),
    S.COL_RESPONSE_STATUS: ("response_status", "ntext"),
    S.COL_REMINDER_NEEDED: ("reminder_needed", "ntext"),
    S.COL_REMINDER_DATE: ("reminder_date", "date"),
    S.COL_FOLLOWUP_COUNT: ("followup_count", "int"),
    S.COL_LAST_FOLLOWUP: ("last_followup_date", "date"),
    S.COL_NEXT_ACTION: ("next_action", "text"),
    S.COL_APP_STATUS: ("app_status", "ntext"),
    S.COL_DEADLINE: ("deadline", "date"),
    S.COL_SUBMITTED: ("submitted", "ntext"),
    S.COL_SUBMISSION_DATE: ("submission_date", "date"),
    S.COL_INTERVIEW: ("interview", "ntext"),
    S.COL_INTERVIEW_DATE: ("interview_date", "date"),
    S.COL_RESULT: ("result", "ntext"),
    S.COL_NOTES: ("notes", "ntext"),
}

# column name -> database column on professors (read only in the tracked view)
PUBLIC: dict[str, str] = {
    S.COL_TITLE: "title",
    S.COL_FACULTY: "faculty",
    S.COL_DEPARTMENT: "department",
    S.COL_FIELD: "eng_field",
    S.COL_AREA: "research_area",
    S.COL_KEYWORDS: "keywords",
    S.COL_PROFILE_URL: "profile_url",
    S.COL_LAB_URL: "lab_url",
    S.COL_SCHOLAR_URL: "scholar_url",
    S.COL_CITATIONS: "citations",
    S.COL_H_INDEX: "h_index",
    S.COL_I10: "i10_index",
    S.COL_FUNDING: "funding_available",
    S.COL_FULLY_FUNDED: "fully_funded",
    S.COL_RA: "ra",
    S.COL_TA: "ta",
    S.COL_FELLOWSHIP: "fellowship",
    S.COL_POSITION: "position_available",
}

_TRACK_COLUMNS = ", ".join(f"t.{db}" for db, _ in PRIVATE.values())
_PUBLIC_COLUMNS = ", ".join(f"p.{db}" for db in PUBLIC.values())

# Shared SELECT for a user's tracked professors. The email is only exposed when it has been
# verified by a moderator, or when the viewer submitted it themselves.
TRACKED_SELECT = f"""
SELECT t.id AS tid, t.track, t.professor_id AS pid, t.created_at AS t_created, t.updated_at AS t_updated,
       {_TRACK_COLUMNS},
       p.name AS p_name, u.name AS p_university, u.country AS p_country,
       {_PUBLIC_COLUMNS},
       CASE WHEN p.email_verified OR p.created_by = t.user_id THEN p.email END AS p_email,
       (SELECT pa.title FROM papers pa WHERE pa.professor_id = p.id ORDER BY pa.citations DESC, pa.year DESC NULLS LAST LIMIT 1) AS p_top_paper,
       p.status AS p_status,
       u.id AS p_university_id, t.program_id AS gid,
       CASE WHEN g.status <> 'rejected' THEN g.name END AS g_name,
       CASE WHEN g.status <> 'rejected' THEN g.intake END AS g_intake,
       CASE WHEN g.status <> 'rejected' THEN g.deadline END AS g_deadline
FROM trackings t
JOIN professors p ON p.id = t.professor_id
JOIN universities u ON u.id = p.university_id
LEFT JOIN programs g ON g.id = t.program_id
"""


def to_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return format(value.normalize(), "f")
    return str(value)


def from_text(kind: str, value) -> object:
    """Convert a text value from an action into a database parameter."""
    text = "" if value is None else str(value).strip()
    if kind == "ntext":
        return text
    if text == "":
        return None
    if kind == "text":
        return text
    if kind == "date":
        d = parse_date(text)
        if d is None:
            raise ValueError(f"Invalid date: {text!r}")
        return d
    if kind == "int":
        return int(float(text))
    if kind == "num":
        return Decimal(text)
    raise ValueError(kind)


def tracked_data(row: dict) -> dict[str, str]:
    """Flatten a TRACKED_SELECT row into the workbook-style column dict."""
    data = {
        S.COL_NAME: row["p_name"],
        S.COL_UNIVERSITY: row["p_university"],
        S.COL_COUNTRY: row["p_country"] or "",
        S.COL_EMAIL: row["p_email"] or "",
        S.COL_TOP_PAPER: row["p_top_paper"] or "",
        S.COL_CREATED: to_text(row["t_created"].date()),
        S.COL_UPDATED: to_text(row["t_updated"].date()),
    }
    for col, db in PUBLIC.items():
        data[col] = to_text(row[db])
    for col, (db, _) in PRIVATE.items():
        data[col] = to_text(row[db])
    if row.get("g_name"):
        data[S.COL_PROGRAM] = row["g_name"] + (f" ({row['g_intake']})" if row.get("g_intake") else "")
    # a deadline you set yourself wins over the shared program's
    if not data[S.COL_DEADLINE] and row.get("g_deadline"):
        data[S.COL_DEADLINE] = to_text(row["g_deadline"])
        data[S.COL_DEADLINE_SOURCE] = "program"
    elif data[S.COL_DEADLINE]:
        data[S.COL_DEADLINE_SOURCE] = "you"
    return data
