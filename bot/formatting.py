"""Telegram HTML message builders. Everything user-controlled is escaped."""

from __future__ import annotations

from datetime import date
from html import escape

from . import schema as S
from .models import Professor, parse_date

MAX_MESSAGE = 3800  # Telegram hard limit is 4096; keep headroom


def e(text: str) -> str:
    return escape(text or "", quote=False)


def _ago(days: int | None) -> str:
    if days is None:
        return ""
    if days == 0:
        return "today"
    return f"{days}d ago" if days > 0 else f"in {-days}d"


def _deadline_text(prof: Professor, today: date) -> str:
    days = prof.deadline_days(today)
    if days is None:
        return ""
    when = prof.get(S.COL_DEADLINE)
    if days < 0:
        return f"{when} (passed {-days}d ago)"
    if days == 0:
        return f"{when} (today)"
    suffix = ", from the program" if prof.get(S.COL_DEADLINE_SOURCE) == "program" else ""
    return f"{when} ({days}d left{suffix})"


def short_line(prof: Professor) -> str:
    score = prof.overall
    tail = f" ({score:.1f})" if score is not None else ""
    return f"{prof.name}, {prof.university}{tail}"


def button_label(prof: Professor, limit: int = 48) -> str:
    text = short_line(prof)
    return text if len(text) <= limit else text[: limit - 1] + "…"


def card(prof: Professor, today: date) -> str:
    lines = [f"<b>{e(prof.name)}</b>"]
    title = prof.get(S.COL_TITLE)
    if title:
        lines[0] += f"  <i>{e(title)}</i>"
    where = [prof.university, prof.get(S.COL_DEPARTMENT), prof.get(S.COL_COUNTRY)]
    lines.append(e(", ".join(w for w in where if w)))

    meta = [S.TRACK_LABELS[prof.track]]
    for col in (S.COL_FIELD, S.COL_AREA):
        if prof.get(col):
            meta.append(prof.get(col))
    lines.append(e(" · ".join(meta)))

    score_bits = []
    if prof.overall is not None:
        score_bits.append(f"Score {prof.overall:.1f}")
    if prof.get(S.COL_AUTO_PRIORITY):
        score_bits.append(f"auto {prof.get(S.COL_AUTO_PRIORITY)}")
    if prof.get(S.COL_RANK):
        score_bits.append(f"rank #{prof.get(S.COL_RANK)}")
    if prof.get(S.COL_PRIORITY):
        score_bits.append(f"priority {prof.get(S.COL_PRIORITY)}")
    if score_bits:
        lines.append(e(" · ".join(score_bits)))
    lines.append("")

    sel = prof.get(S.COL_SELECTED)
    if sel:
        lines.append(f"Selected: {e(sel)}")
    lines.append(f"Application: {e(prof.app_status or 'Not set')}")
    if prof.get(S.COL_PROGRAM):
        lines.append(f"Program: {e(prof.get(S.COL_PROGRAM))}")

    if prof.is_yes(S.COL_CONTACTED):
        age = _ago(prof.contact_age(today))
        row = f"Contacted {e(prof.get(S.COL_CONTACT_DATE))}"
        if age:
            row += f" ({age})"
        fu = prof.get(S.COL_FOLLOWUP_COUNT)
        if fu and fu != "0":
            row += f", {e(fu)} follow-up(s)"
        lines.append(row)
        resp = prof.get(S.COL_RESPONSE_STATUS)
        if prof.get(S.COL_RESPONSE_RECEIVED).lower() == "yes":
            lines.append(f"Reply: {e(resp or 'received')} ({e(prof.get(S.COL_RESPONSE_DATE))})")
        else:
            lines.append("Reply: waiting")
    else:
        lines.append("Not contacted yet")

    state = prof.reminder_state(today)
    if state != "none":
        label = {"overdue": "OVERDUE", "due": "due today", "scheduled": "scheduled"}[state]
        lines.append(f"Reminder: {label} {e(prof.get(S.COL_REMINDER_DATE))}".rstrip())

    deadline = _deadline_text(prof, today)
    if deadline:
        lines.append(f"Deadline: {e(deadline)}")

    if prof.get(S.COL_FUNDING):
        funding = f"Funding: {e(prof.get(S.COL_FUNDING))}"
        if prof.get(S.COL_FULLY_FUNDED):
            funding += f", fully funded: {e(prof.get(S.COL_FULLY_FUNDED))}"
        lines.append(funding)

    lines.append("")
    email = prof.get(S.COL_EMAIL)
    lines.append(f"Email: {e(email)}" if email else "Email: missing")
    for label, col in (("Profile", S.COL_PROFILE_URL), ("Scholar", S.COL_SCHOLAR_URL)):
        url = prof.get(col)
        if url.startswith(("http://", "https://")):
            lines.append(f'<a href="{escape(url, quote=True)}">{label}</a>')
    best = prof.get(S.COL_BEST_PAPER)
    if best:
        lines.append(f"Paper: {e(best)}")
    notes = prof.get(S.COL_NOTES)
    if notes:
        shown = notes if len(notes) <= 400 else "…" + notes[-400:]
        lines.append("")
        lines.append(f"<i>{e(shown)}</i>")
    return "\n".join(lines)[:MAX_MESSAGE]


def stats(profs: list[Professor], today: date) -> str:
    def n(pred) -> int:
        return sum(1 for p in profs if pred(p))

    by_track = {t: n(lambda p, t=t: p.track == t) for t in S.TRACKS}
    lines = [
        "<b>Overview</b>",
        f"Professors: {len(profs)} (Master's {by_track['M']}, Doctorate {by_track['D']})",
        f"Selected: {n(lambda p: p.is_yes(S.COL_SELECTED))}",
        f"High priority: {n(lambda p: p.get(S.COL_PRIORITY) == 'High')}",
        "",
        "<b>Outreach</b>",
        f"Contacted: {n(lambda p: p.is_yes(S.COL_CONTACTED))}",
        f"Awaiting reply: {n(lambda p: p.awaiting_reply)}",
        f"Replies: {n(lambda p: p.get(S.COL_RESPONSE_RECEIVED).lower() == 'yes')}"
        f" (positive {n(lambda p: p.get(S.COL_RESPONSE_STATUS) == 'Positive')})",
        f"Reminders due: {n(lambda p: p.reminder_state(today) == 'due')}, "
        f"overdue: {n(lambda p: p.reminder_state(today) == 'overdue')}",
        "",
        "<b>Applications</b>",
        f"Submitted: {n(lambda p: p.submitted)}",
        f"Interviews: {n(lambda p: p.is_yes(S.COL_INTERVIEW))}",
        f"Accepted: {n(lambda p: p.get(S.COL_RESULT) == 'Accepted')}, "
        f"rejected: {n(lambda p: p.get(S.COL_RESULT) == 'Rejected')}",
    ]
    return "\n".join(lines)


def chunk(text: str, limit: int = MAX_MESSAGE) -> list[str]:
    """Split on line boundaries so HTML tags never break across messages."""
    if len(text) <= limit:
        return [text]
    parts, current = [], ""
    for line in text.split("\n"):
        if len(current) + len(line) + 1 > limit and current:
            parts.append(current)
            current = ""
        current += line + "\n"
    if current.strip():
        parts.append(current)
    return parts


__all__ = ["button_label", "card", "chunk", "e", "parse_date", "short_line", "stats"]


def _yn(label: str, value: str | None) -> str:
    return f"{label}: {e(value)}" if value else ""


def public_card(view: dict, papers: list[dict] | tuple = ()) -> str:
    """The shared catalog entry. Contains no per-user data."""
    lines = [f"<b>{e(view['name'])}</b>" + (f"  <i>{e(view['title'])}</i>" if view.get("title") else "")]
    where = [view["university"], view.get("department"), view.get("country")]
    lines.append(e(", ".join(w for w in where if w)))
    meta = [m for m in (view.get("eng_field"), view.get("research_area")) if m]
    if meta:
        lines.append(e(" · ".join(meta)))
    if view.get("keywords"):
        lines.append(f"Keywords: {e(view['keywords'])}")
    metrics = []
    if view.get("h_index") is not None:
        metrics.append(f"h-index {view['h_index']}")
    if view.get("citations") is not None:
        metrics.append(f"{view['citations']} citations")
    if view.get("i10_index") is not None:
        metrics.append(f"i10 {view['i10_index']}")
    if metrics:
        checked = view.get("metrics_checked_on")
        source = {"openalex": "OpenAlex", "user": "community"}.get(view.get("metrics_source") or "", "")
        note = ", ".join(x for x in (source, f"checked {checked}" if checked else "") if x)
        lines.append(" · ".join(metrics) + (f" ({note})" if note else ""))
    if papers:
        lines.append("Most cited papers:")
        for p in papers:
            year = f" ({p['year']})" if p.get("year") else ""
            title = e(p["title"][:90])
            link = p.get("url") or ""
            label = f'<a href="{escape(link, quote=True)}">{title}</a>' if link.startswith("http") else title
            lines.append(f"- {label}{year}, {p['citations']} citations")
    funding = [
        _yn("funding", view.get("funding_available")),
        _yn("fully funded", view.get("fully_funded")),
        _yn("RA", view.get("ra")),
        _yn("TA", view.get("ta")),
        _yn("fellowship", view.get("fellowship")),
        _yn("open position", view.get("position_available")),
    ]
    funding = [f for f in funding if f]
    if funding:
        lines.append("Funding (reported): " + ", ".join(funding))
    lines.append("")
    if view.get("email"):
        suffix = "" if view.get("email_verified") else " (unverified, only you see this)"
        lines.append(f"Email: {e(view['email'])}{suffix}")
    for label, key in (("Profile", "profile_url"), ("Lab", "lab_url"), ("Scholar", "scholar_url")):
        url = view.get(key) or ""
        if url.startswith(("http://", "https://")):
            lines.append(f'<a href="{escape(url, quote=True)}">{label}</a>')
    if view["status"] == "pending":
        lines.append("")
        lines.append("<i>Waiting for moderator review. Only you can see this entry for now.</i>")
    return "\n".join(lines)[:MAX_MESSAGE]


def program_card(view: dict, today: date) -> str:
    """A shared program entry. Contains nothing about any user."""
    degree = "Doctorate" if view["track"] == "D" else "Master's"
    head = (
        f"<b>{e(view['name'])}</b>  <i>{degree}"
        + (f", {e(view['intake'])}" if view.get("intake") else "")
        + "</i>"
    )
    lines = [head, e(", ".join(x for x in (view["university"], view.get("country")) if x))]
    deadline = view.get("deadline")
    if deadline:
        days = (deadline - today).days
        when = (
            f"passed {-days}d ago, a correction is welcome"
            if days < 0
            else ("today" if days == 0 else f"{days}d left")
        )
        line = f"Deadline: {deadline.isoformat()} ({when})"
        src = view.get("deadline_source_url") or ""
        if src.startswith(("http://", "https://")):
            line += f' <a href="{escape(src, quote=True)}">source</a>'
        lines.append(line)
    else:
        lines.append("Deadline: not listed yet")
    for label, key in (
        ("Language", "language_test"),
        ("Requirements", "requirements"),
        ("Tuition", "tuition"),
        ("Funding", "funding_info"),
    ):
        if view.get(key):
            lines.append(f"{label}: {e(view[key])}")
    url = view.get("url") or ""
    if url.startswith(("http://", "https://")):
        lines.append(f'<a href="{escape(url, quote=True)}">Program page</a>')
    if view["status"] == "pending":
        lines += ["", "<i>Waiting for moderator review. Only you can see this entry for now.</i>"]
    elif view.get("reviewed_at"):
        lines += ["", f"Last verified {view['reviewed_at'].date().isoformat()}"]
    return "\n".join(lines)[:MAX_MESSAGE]
