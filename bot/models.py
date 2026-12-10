"""Professor records and the small amount of date logic the bot needs."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import date, datetime

from . import schema as S

_DATE_FORMATS = ("%Y-%m-%d", "%Y/%m/%d", "%d.%m.%Y", "%d/%m/%Y", "%b %d, %Y", "%d %b %Y")


def parse_date(value: str | None) -> date | None:
    """Parse the date formats the template and Google Sheets commonly produce."""
    if not value:
        return None
    value = value.strip()
    if not value:
        return None
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    return None


def fmt_date(d: date) -> str:
    return d.strftime(S.DATE_FORMAT)


def parse_float(value: str | None) -> float | None:
    if value is None:
        return None
    try:
        return float(str(value).strip().replace(",", ""))
    except ValueError:
        return None


@dataclass
class Professor:
    track: str  # "M" or "D"
    row: int  # 1-based sheet row
    data: dict[str, str] = field(default_factory=dict)

    def get(self, column: str) -> str:
        return (self.data.get(column) or "").strip()

    def is_yes(self, column: str) -> bool:
        return self.get(column).lower() == "yes"

    @property
    def name(self) -> str:
        return self.get(S.COL_NAME)

    @property
    def university(self) -> str:
        return self.get(S.COL_UNIVERSITY)

    @property
    def key(self) -> str:
        """Short fingerprint used in callback data to detect moved rows."""
        raw = f"{self.name.lower()}|{self.university.lower()}"
        return hashlib.md5(raw.encode("utf-8"), usedforsecurity=False).hexdigest()[:6]

    @property
    def last_name(self) -> str:
        parts = [p for p in self.name.replace(",", " ").split() if p]
        return parts[-1] if parts else ""

    @property
    def overall(self) -> float | None:
        return parse_float(self.get(S.COL_OVERALL))

    @property
    def app_status(self) -> str:
        return self.get(S.COL_APP_STATUS)

    @property
    def is_closed(self) -> bool:
        return self.app_status in S.CLOSED_APP_STATUSES

    # ---- derived state (computed here so it works even without sheet formulas) ----
    def reminder_state(self, today: date) -> str:
        """One of: none, scheduled, due, overdue."""
        if not self.is_yes(S.COL_REMINDER_NEEDED):
            return "none"
        d = parse_date(self.get(S.COL_REMINDER_DATE))
        if d is None:
            return "scheduled"
        if d < today:
            return "overdue"
        if d == today:
            return "due"
        return "scheduled"

    def deadline_days(self, today: date) -> int | None:
        d = parse_date(self.get(S.COL_DEADLINE))
        return None if d is None else (d - today).days

    def contact_age(self, today: date) -> int | None:
        d = parse_date(self.get(S.COL_CONTACT_DATE))
        return None if d is None else (today - d).days

    def last_touch_age(self, today: date) -> int | None:
        """Days since the last outreach (follow-up if any, else first contact)."""
        d = parse_date(self.get(S.COL_LAST_FOLLOWUP)) or parse_date(self.get(S.COL_CONTACT_DATE))
        return None if d is None else (today - d).days

    @property
    def awaiting_reply(self) -> bool:
        return self.is_yes(S.COL_CONTACTED) and self.get(S.COL_RESPONSE_RECEIVED).lower() != "yes"

    @property
    def submitted(self) -> bool:
        return self.is_yes(S.COL_SUBMITTED) or self.app_status in {
            "Submitted",
            "Interview",
            "Accepted",
        }
