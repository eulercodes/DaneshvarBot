"""Export deadlines and reminders as an iCalendar (.ics) file.

All-day events, built by hand to keep the bot dependency-free. Text is escaped and long lines
folded as RFC 5545 requires, so calendar apps accept the file.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from . import schema as S
from .models import Professor, parse_date


def _escape(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r", "")
        .replace("\n", "\\n")
    )


def _fold(line: str) -> list[str]:
    """Fold to 75 octets per line without splitting a UTF-8 character."""
    out: list[str] = []
    current = ""
    for ch in line:
        limit = 75 if not out else 74  # continuation lines start with a space
        if len((current + ch).encode()) > limit:
            out.append(current)
            current = ch
        else:
            current += ch
    out.append(current)
    return [out[0]] + [" " + x for x in out[1:]]


def _event(uid: str, day: date, summary: str, stamp: str, description: str = "") -> list[str]:
    lines = [
        "BEGIN:VEVENT",
        f"UID:{uid}@daneshvar",
        f"DTSTAMP:{stamp}",
        f"DTSTART;VALUE=DATE:{day:%Y%m%d}",
        f"DTEND;VALUE=DATE:{day + timedelta(days=1):%Y%m%d}",
        f"SUMMARY:{_escape(summary)}",
    ]
    if description:
        lines.append(f"DESCRIPTION:{_escape(description)}")
    lines.append("END:VEVENT")
    return lines


def build_ics(profs: list[Professor], today: date, now: datetime | None = None) -> tuple[str, int]:
    """Return (ics text, number of events). Only upcoming, still-open items are included."""
    stamp = (now or datetime.now(UTC)).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Daneshvar//Tracker//EN",
        "CALSCALE:GREGORIAN",
        "X-WR-CALNAME:Daneshvar",
    ]
    count = 0
    for p in profs:
        if p.is_closed:
            continue
        who = f"{p.name}, {p.university}"
        deadline = parse_date(p.get(S.COL_DEADLINE))
        if deadline and deadline >= today and not p.submitted:
            lines += _event(
                f"deadline-{p.tid}",
                deadline,
                f"Deadline: {p.university} ({p.name})",
                stamp,
                f"Application deadline for {who}.",
            )
            count += 1
        remind = parse_date(p.get(S.COL_REMINDER_DATE))
        if p.is_yes(S.COL_REMINDER_NEEDED) and remind and remind >= today:
            lines += _event(
                f"reminder-{p.tid}",
                remind,
                f"Follow up: {p.name}",
                stamp,
                f"Reminder to follow up with {who}.",
            )
            count += 1
    lines.append("END:VCALENDAR")
    folded = [part for line in lines for part in _fold(line)]
    return "\r\n".join(folded) + "\r\n", count
