"""Status transitions. Pure functions: they return the cells to change, nothing else.

Keeping these free of Telegram and Google code makes the workflow logic easy to
test and to adapt. Each function receives the current professor and today's date
and returns ``{column: new value}``.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta

from . import schema as S
from .models import Professor, fmt_date

DEFAULT_REMINDER_DAYS = 7


def _advance_status(prof: Professor, target: str) -> dict[str, str]:
    """Move the application status forward, never backwards past 'Preparing Application'."""
    if prof.app_status in S.EARLY_APP_STATUSES:
        return {S.COL_APP_STATUS: target}
    return {}


def contacted(prof: Professor, today: date) -> dict[str, str]:
    changes = {
        S.COL_CONTACTED: "Yes",
        S.COL_RESPONSE_RECEIVED: "No",
        S.COL_RESPONSE_STATUS: "Waiting",
        S.COL_REMINDER_NEEDED: "Yes",
        S.COL_REMINDER_DATE: fmt_date(today + timedelta(days=DEFAULT_REMINDER_DAYS)),
    }
    if not prof.get(S.COL_CONTACT_DATE):
        changes[S.COL_CONTACT_DATE] = fmt_date(today)
    if not prof.get(S.COL_CONTACT_METHOD):
        changes[S.COL_CONTACT_METHOD] = "Email"
    if not prof.get(S.COL_FOLLOWUP_COUNT):
        changes[S.COL_FOLLOWUP_COUNT] = "0"
    changes.update(_advance_status(prof, "Waiting for Reply"))
    return changes


def followup(prof: Professor, today: date) -> dict[str, str]:
    try:
        count = int(float(prof.get(S.COL_FOLLOWUP_COUNT) or 0))
    except ValueError:
        count = 0
    changes = {
        S.COL_CONTACTED: "Yes",
        S.COL_FOLLOWUP_COUNT: str(count + 1),
        S.COL_LAST_FOLLOWUP: fmt_date(today),
        S.COL_REMINDER_NEEDED: "Yes",
        S.COL_REMINDER_DATE: fmt_date(today + timedelta(days=DEFAULT_REMINDER_DAYS)),
    }
    if not prof.get(S.COL_CONTACT_DATE):
        changes[S.COL_CONTACT_DATE] = fmt_date(today)
    if prof.get(S.COL_RESPONSE_RECEIVED).lower() != "yes":
        changes[S.COL_RESPONSE_RECEIVED] = "No"
        changes[S.COL_RESPONSE_STATUS] = "Waiting"
    changes.update(_advance_status(prof, "Waiting for Reply"))
    return changes


def response(prof: Professor, today: date, code: str) -> dict[str, str]:
    outcome = S.RESPONSE_OUTCOMES[code]
    changes = {
        S.COL_CONTACTED: "Yes",
        S.COL_RESPONSE_RECEIVED: "Yes",
        S.COL_RESPONSE_DATE: fmt_date(today),
        S.COL_RESPONSE_STATUS: outcome,
        S.COL_REMINDER_NEEDED: "No",
    }
    if not prof.get(S.COL_CONTACT_DATE):
        changes[S.COL_CONTACT_DATE] = fmt_date(today)
    if code == "pos":
        changes.update(_advance_status(prof, "Preparing Application"))
    return changes


def snooze(prof: Professor, today: date, days: int) -> dict[str, str]:
    """Push the reminder out ``days`` from today (not from the old date)."""
    return {
        S.COL_REMINDER_NEEDED: "Yes",
        S.COL_REMINDER_DATE: fmt_date(today + timedelta(days=days)),
    }


def clear_reminder(prof: Professor, today: date) -> dict[str, str]:
    return {S.COL_REMINDER_NEEDED: "No", S.COL_REMINDER_DATE: ""}


def set_selected(prof: Professor, today: date, value: str) -> dict[str, str]:
    changes = {S.COL_SELECTED: value}
    if value == "Yes":
        changes.update(
            _advance_status(prof, "Shortlisted")
            if prof.app_status in {"", "Not Started", "Researching"}
            else {}
        )
    return changes


def set_priority(prof: Professor, today: date, value: str) -> dict[str, str]:
    return {S.COL_PRIORITY: value}


def set_fit(prof: Professor, today: date, score: int) -> dict[str, str]:
    return {S.COL_FIT: str(max(0, min(10, int(score))))}


def submitted(prof: Professor, today: date) -> dict[str, str]:
    return {
        S.COL_SUBMITTED: "Yes",
        S.COL_SUBMISSION_DATE: fmt_date(today),
        S.COL_APP_STATUS: "Submitted",
    }


def interview(prof: Professor, today: date) -> dict[str, str]:
    return {S.COL_INTERVIEW: "Yes", S.COL_APP_STATUS: "Interview"}


RESULT_CODES = {"a": "Accepted", "r": "Rejected", "w": "Waitlisted", "n": "No Offer", "p": "Pending"}


def result(prof: Professor, today: date, code: str) -> dict[str, str]:
    value = RESULT_CODES[code]
    changes = {S.COL_RESULT: value}
    if value in {"Accepted", "Rejected"}:
        changes[S.COL_APP_STATUS] = value
        changes[S.COL_REMINDER_NEEDED] = "No"
    return changes


def app_status(prof: Professor, today: date, index: int) -> dict[str, str]:
    return {S.COL_APP_STATUS: S.APP_STATUSES[index]}


def add_note(prof: Professor, today: date, text: str) -> dict[str, str]:
    existing = prof.get(S.COL_NOTES)
    entry = f"[{fmt_date(today)}] {text.strip()}"
    return {S.COL_NOTES: f"{existing}\n{entry}" if existing else entry}


# Registry used by the callback handler: action code -> (function, takes an argument)
ACTIONS: dict[str, Callable[..., dict[str, str]]] = {
    "ct": contacted,
    "fu": followup,
    "rs": response,
    "sz": snooze,
    "nr": clear_reminder,
    "se": set_selected,
    "pr": set_priority,
    "fs": set_fit,
    "sb": submitted,
    "iv": interview,
    "rz": result,
    "as": app_status,
}

SELECT_CODES = {"y": "Yes", "m": "Maybe", "n": "No"}
PRIORITY_CODES = {"h": "High", "m": "Medium", "l": "Low"}


def run(code: str, prof: Professor, today: date, arg: str | None) -> dict[str, str]:
    """Resolve an action code (+ optional arg) from callback data into cell changes."""
    fn = ACTIONS[code]
    if code == "rs":
        return fn(prof, today, arg)
    if code == "sz":
        return fn(prof, today, int(arg))
    if code == "se":
        return fn(prof, today, SELECT_CODES[arg])
    if code == "pr":
        return fn(prof, today, PRIORITY_CODES[arg])
    if code == "rz":
        return fn(prof, today, arg)
    if code == "fs":
        return fn(prof, today, int(arg))
    if code == "as":
        return fn(prof, today, int(arg))
    return fn(prof, today)
