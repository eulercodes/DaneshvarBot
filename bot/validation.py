"""Input validation shared by the add flow, edit suggestions and file import."""

from __future__ import annotations

import re
from datetime import date, timedelta
from urllib.parse import urlparse

from . import schema as S

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")
TRI = {"yes": "Yes", "no": "No", "unknown": "Unknown", "y": "Yes", "n": "No", "?": "Unknown"}


def text(value: str | None, limit: int = 200) -> str:
    value = " ".join((value or "").split())
    return value[:limit]


def url(value: str | None) -> str:
    """Return a clean http(s) URL or raise ValueError."""
    value = (value or "").strip()
    if not value:
        return ""
    if not re.match(r"^https?://", value, re.I):
        # Reject other schemes (javascript:, data:, mailto:, ftp://) instead of prefixing them.
        if "://" in value or re.match(r"^[a-z][a-z0-9+.-]*:(?!\d)", value, re.I):
            raise ValueError("Only http and https links are accepted.")
        value = "https://" + value
    parts = urlparse(value)
    host = parts.hostname or ""
    if parts.scheme.lower() not in {"http", "https"} or "." not in host or " " in value:
        raise ValueError("That does not look like a web address.")
    if len(value) > 500:
        raise ValueError("That web address is too long.")
    return value


def email(value: str | None) -> str:
    value = (value or "").strip().lower()
    if not value:
        return ""
    if not EMAIL_RE.match(value) or len(value) > 254:
        raise ValueError("That does not look like an email address.")
    return value


def integer(value: str | None, maximum: int = 10_000_000) -> int | None:
    value = (value or "").strip().replace(",", "")
    if not value:
        return None
    try:
        n = int(float(value))
    except ValueError:
        raise ValueError("Please send a whole number.") from None
    if not 0 <= n <= maximum:
        raise ValueError("That number is out of range.")
    return n


def iso_date(value: str | None) -> str:
    """A calendar date as YYYY-MM-DD, not absurdly far in the past or future."""
    from .models import parse_date

    d = parse_date((value or "").strip())
    if d is None:
        raise ValueError("Please use the format YYYY-MM-DD, for example 2027-01-15.")
    today = date.today()
    if not today - timedelta(days=60) <= d <= today + timedelta(days=900):
        raise ValueError("That date looks wrong. Send the next application deadline as YYYY-MM-DD.")
    return d.isoformat()


def tri(value: str | None) -> str | None:
    value = (value or "").strip().lower()
    if not value:
        return None
    if value not in TRI:
        raise ValueError("Please answer Yes, No or Unknown.")
    return TRI[value]


def eng_field(value: str | None) -> str | None:
    value = " ".join((value or "").split())
    if not value:
        return None
    for allowed in S.ENGINEERING_FIELDS:
        if value.lower() == allowed.lower():
            return allowed
    raise ValueError("Field must be CE, EE, CE / EE or Other.")


# Fields a user may suggest changes to on an approved professor.
# code -> (label, column, validator, needs source)
EDITABLE = {
    "email": ("Email", "email", email, True),
    "profile": ("Profile URL", "profile_url", url, False),
    "lab": ("Lab URL", "lab_url", url, False),
    "scholar": ("Scholar URL", "scholar_url", url, False),
    "area": ("Research area", "research_area", lambda v: text(v, 120), False),
    "keywords": ("Keywords", "keywords", lambda v: text(v, 200), False),
    "dept": ("Department", "department", lambda v: text(v, 120), False),
    "faculty": ("Faculty", "faculty", lambda v: text(v, 120), False),
    "title": ("Title", "title", lambda v: text(v, 60), False),
    "field": ("Engineering field", "eng_field", eng_field, False),
    "h": ("h-index", "h_index", integer, True),
    "cites": ("Citations", "citations", integer, True),
    "i10": ("i10-index", "i10_index", integer, True),
    "funding": ("Funding available", "funding_available", tri, False),
    "full": ("Fully funded", "fully_funded", tri, False),
    "ra": ("RA positions", "ra", tri, False),
    "ta": ("TA positions", "ta", tri, False),
    "fellow": ("Fellowship", "fellowship", tri, False),
    "position": ("Open position", "position_available", tri, False),
}


# Fields of a program that users may suggest changes to.
# code -> (label, column, validator, needs source)
PROGRAM_EDITABLE = {
    "deadline": ("Application deadline", "deadline", iso_date, True),
    "intake": ("Intake", "intake", lambda v: text(v, 40), False),
    "url": ("Program page", "url", url, False),
    "language": ("Language requirement", "language_test", lambda v: text(v, 120), False),
    "reqs": ("Requirements", "requirements", lambda v: text(v, 500), False),
    "tuition": ("Tuition and fees", "tuition", lambda v: text(v, 200), False),
    "funding": ("Funding information", "funding_info", lambda v: text(v, 300), False),
}


def editable_for(entity: str) -> dict:
    return PROGRAM_EDITABLE if entity == "program" else EDITABLE
