"""Daily digest: what needs attention today."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from . import schema as S
from .formatting import e
from .models import Professor

DEADLINE_WINDOW_DAYS = 14
STALE_AFTER_DAYS = 7
SECTION_LIMIT = 5


@dataclass
class Digest:
    overdue: list[Professor] = field(default_factory=list)
    due_today: list[Professor] = field(default_factory=list)
    deadlines: list[tuple[Professor, int]] = field(default_factory=list)
    stale: list[Professor] = field(default_factory=list)
    unsent: list[Professor] = field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not (self.overdue or self.due_today or self.deadlines or self.stale or self.unsent)

    def focus(self) -> list[Professor]:
        """Professors worth a one-tap button under the digest (most urgent first)."""
        seen: dict[tuple[str, int], Professor] = {}
        for p in [*self.overdue, *self.due_today, *(p for p, _ in self.deadlines), *self.stale]:
            seen.setdefault((p.track, p.tid), p)
        return list(seen.values())[:SECTION_LIMIT]


def build(profs: list[Professor], today: date) -> Digest:
    d = Digest()
    reminded: set[tuple[str, int]] = set()
    for p in profs:
        if p.is_closed:
            continue
        state = p.reminder_state(today)
        if state == "overdue":
            d.overdue.append(p)
            reminded.add((p.track, p.tid))
        elif state == "due":
            d.due_today.append(p)
            reminded.add((p.track, p.tid))
        days = p.deadline_days(today)
        if days is not None and 0 <= days <= DEADLINE_WINDOW_DAYS and not p.submitted:
            d.deadlines.append((p, days))
        age = p.last_touch_age(today)
        if (
            p.awaiting_reply
            and age is not None
            and age >= STALE_AFTER_DAYS
            and (p.track, p.tid) not in reminded
        ):
            d.stale.append(p)
        if p.is_yes(S.COL_SELECTED) and not p.is_yes(S.COL_CONTACTED):
            d.unsent.append(p)
    d.overdue.sort(key=lambda p: p.get(S.COL_REMINDER_DATE))
    d.deadlines.sort(key=lambda t: t[1])
    return d


def _section(title: str, lines: list[str]) -> list[str]:
    if not lines:
        return []
    shown = lines[:SECTION_LIMIT]
    extra = len(lines) - len(shown)
    out = [f"<b>{title}</b> ({len(lines)})", *shown]
    if extra > 0:
        out.append(f"... and {extra} more")
    out.append("")
    return out


def render(d: Digest, today: date) -> str:
    def who(p: Professor) -> str:
        return f"{e(p.name)}, {e(p.university)}"

    lines = [f"<b>Daneshvar digest</b>  {today:%a %d %b}", ""]
    lines += _section(
        "Overdue reminders",
        [f"{who(p)} (since {e(p.get(S.COL_REMINDER_DATE))})" for p in d.overdue],
    )
    lines += _section("Reminders for today", [who(p) for p in d.due_today])
    lines += _section(
        "Deadlines soon",
        [f"{who(p)}: {'today' if days == 0 else f'{days}d'}" for p, days in d.deadlines],
    )
    lines += _section(
        f"No reply for {STALE_AFTER_DAYS}+ days",
        [f"{who(p)} ({p.last_touch_age(today)}d)" for p in d.stale],
    )
    lines += _section("Selected but not contacted", [who(p) for p in d.unsent])
    return "\n".join(lines).strip()
