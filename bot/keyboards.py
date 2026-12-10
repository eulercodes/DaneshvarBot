"""Inline keyboards and callback-data helpers.

Callback data is limited to 64 bytes by Telegram, so every payload is short:
``a:<action>:<track>:<row>:<key>[:<arg>]`` where ``key`` is a 6 character
fingerprint of the professor row (see Professor.key).
"""

from __future__ import annotations

from telegram import InlineKeyboardButton as Btn
from telegram import InlineKeyboardMarkup as Markup

from . import schema as S
from .formatting import button_label
from .models import Professor


def cb(*parts: object) -> str:
    data = ":".join(str(p) for p in parts)
    assert len(data.encode()) <= 64, f"callback data too long: {data}"
    return data


def ref(p: Professor) -> tuple[str, int, str]:
    return (p.track, p.row, p.key)


def card_keyboard(p: Professor) -> Markup:
    t, r, k = ref(p)
    return Markup(
        [
            [
                Btn("Contacted", callback_data=cb("a", "ct", t, r, k)),
                Btn("Sent follow-up", callback_data=cb("a", "fu", t, r, k)),
            ],
            [
                Btn("Reply >", callback_data=cb("m", "reply", t, r, k)),
                Btn("Reminder >", callback_data=cb("m", "rem", t, r, k)),
            ],
            [
                Btn("Priority >", callback_data=cb("m", "prio", t, r, k)),
                Btn("Application >", callback_data=cb("m", "app", t, r, k)),
            ],
            [
                Btn("Add note", callback_data=cb("n", t, r, k)),
                Btn("Draft email >", callback_data=cb("m", "draft", t, r, k)),
            ],
        ]
    )


def menu_keyboard(menu: str, p: Professor) -> Markup:
    t, r, k = ref(p)
    back = [Btn("< Back", callback_data=cb("m", "main", t, r, k))]

    def a(label: str, code: str, arg: object | None = None) -> Btn:
        parts = ["a", code, t, r, k] + ([arg] if arg is not None else [])
        return Btn(label, callback_data=cb(*parts))

    if menu == "reply":
        rows = [
            [a("Positive", "rs", "pos"), a("Neutral", "rs", "neu"), a("Negative", "rs", "neg")],
            [a("No spots", "rs", "nos"), a("Referred", "rs", "ref"), a("Replied", "rs", "rep")],
        ]
    elif menu == "rem":
        rows = [
            [a("In 3 days", "sz", 3), a("In 7 days", "sz", 7), a("In 14 days", "sz", 14)],
            [a("Clear reminder", "nr")],
        ]
    elif menu == "prio":
        rows = [
            [a("Select: Yes", "se", "y"), a("Maybe", "se", "m"), a("No", "se", "n")],
            [a("High", "pr", "h"), a("Medium", "pr", "m"), a("Low", "pr", "l")],
        ]
    elif menu == "app":
        withdrawn = S.APP_STATUSES.index("Withdrawn")
        researching = S.APP_STATUSES.index("Researching")
        rows = [
            [a("Submitted", "sb"), a("Interview", "iv")],
            [a("Accepted", "rz", "a"), a("Rejected", "rz", "r"), a("Waitlisted", "rz", "w")],
            [a("Researching", "as", researching), a("Withdrawn", "as", withdrawn)],
        ]
    elif menu == "draft":
        rows = [
            [
                Btn("First contact", callback_data=cb("d", "first", t, r, k)),
                Btn("Follow-up", callback_data=cb("d", "follow", t, r, k)),
                Btn("Thank you", callback_data=cb("d", "thanks", t, r, k)),
            ],
        ]
    else:
        return card_keyboard(p)
    return Markup([*rows, back])


def open_buttons(profs: list[Professor]) -> list[list[Btn]]:
    return [[Btn(button_label(p), callback_data=cb("c", *ref(p)))] for p in profs]


def list_keyboard(profs: list[Professor], flt: str, page: int, pages: int) -> Markup:
    rows = open_buttons(profs)
    nav = []
    if page > 0:
        nav.append(Btn("< Prev", callback_data=cb("l", flt, page - 1)))
    if page < pages - 1:
        nav.append(Btn("Next >", callback_data=cb("l", flt, page + 1)))
    if nav:
        rows.append(nav)
    return Markup(rows)
