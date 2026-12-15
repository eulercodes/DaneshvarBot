"""The getting-started checklist shown to new users."""

from __future__ import annotations

from dataclasses import dataclass

from . import schema as S
from .models import Professor


@dataclass(frozen=True)
class Step:
    label: str
    done: bool
    hint: str


def steps(timezone: str, default_timezone: str, profs: list[Professor]) -> list[Step]:
    return [
        Step(
            "Set your timezone",
            timezone != default_timezone,
            "Send /timezone Region/City, e.g. /timezone Asia/Tehran",
        ),
        Step("Track your first professor", bool(profs), "Use /find <topic> to search, or /add to add one"),
        Step(
            "Log an email you sent",
            any(p.is_yes(S.COL_CONTACTED) for p in profs),
            "Open a professor and tap Contacted",
        ),
        Step(
            "Set a reminder or a deadline",
            any(p.is_yes(S.COL_REMINDER_NEEDED) or p.get(S.COL_DEADLINE) for p in profs),
            "On a professor card tap Reminder, then choose a day count",
        ),
    ]


def complete(items: list[Step]) -> bool:
    return all(s.done for s in items)


def render(items: list[Step]) -> str:
    done = sum(s.done for s in items)
    lines = [f"<b>Getting started</b> ({done} of {len(items)} done)"]
    next_hint = ""
    for i, s in enumerate(items, 1):
        lines.append(f"{i}. [{'x' if s.done else ' '}] {s.label}")
        if not s.done and not next_hint:
            next_hint = s.hint
    if next_hint:
        lines += ["", f"Next: {next_hint}"]
    return "\n".join(lines)
