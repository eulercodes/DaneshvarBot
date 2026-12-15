"""Inline keyboards and callback-data helpers.

Callback data is limited to 64 bytes. Private rows are addressed by tracking id and every
handler re-checks in SQL that the tapping user owns that id, so tampering with a button
cannot reach someone else's data.

    c:<tid>                      open a tracked professor
    a:<action>:<tid>[:<arg>]     change status
    m:<menu>:<tid>               open a submenu
    n:<tid>   d:<tpl>:<tid>      note, email draft
    p:<pid>   t:<pid>:<M|D>      public professor view, start tracking
    l:<filter>:<page>            lists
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


def card_keyboard(p: Professor, undo: bool = False) -> Markup:
    t = p.tid
    undo_row = [[Btn("Undo last change", callback_data=cb("z", t))]] if undo else []
    return Markup(
        undo_row
        + [
            [
                Btn("Contacted", callback_data=cb("a", "ct", t)),
                Btn("Sent follow-up", callback_data=cb("a", "fu", t)),
            ],
            [
                Btn("Reply >", callback_data=cb("m", "reply", t)),
                Btn("Reminder >", callback_data=cb("m", "rem", t)),
            ],
            [
                Btn("Priority >", callback_data=cb("m", "prio", t)),
                Btn("Application >", callback_data=cb("m", "app", t)),
            ],
            [
                Btn("Add note", callback_data=cb("n", t)),
                Btn("Draft email >", callback_data=cb("m", "draft", t)),
            ],
            [Btn("Program >", callback_data=cb("m", "prog", t))],
            [
                Btn("Public page", callback_data=cb("p", p.pid)),
                Btn("Stop tracking", callback_data=cb("m", "del", t)),
            ],
        ]
    )


def menu_keyboard(menu: str, p: Professor) -> Markup:
    t = p.tid
    back = [Btn("< Back", callback_data=cb("m", "main", t))]

    def a(label: str, code: str, arg: object | None = None) -> Btn:
        parts = ["a", code, t] + ([arg] if arg is not None else [])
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
            [a(f"Fit {n}", "fs", n) for n in (5, 6, 7)],
            [a(f"Fit {n}", "fs", n) for n in (8, 9, 10)],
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
                Btn("First contact", callback_data=cb("d", "first", t)),
                Btn("Follow-up", callback_data=cb("d", "follow", t)),
                Btn("Thank you", callback_data=cb("d", "thanks", t)),
            ],
        ]
    elif menu == "del":
        rows = [[Btn("Yes, remove from my list", callback_data=cb("x", t, "y"))]]
    else:
        return card_keyboard(p)
    return Markup([*rows, back])


def open_buttons(profs: list[Professor]) -> list[list[Btn]]:
    return [[Btn(button_label(p), callback_data=cb("c", p.tid))] for p in profs]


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


def hit_buttons(hits: list[dict]) -> list[list[Btn]]:
    rows = []
    for h in hits:
        mark = " (tracked)" if h.get("tracked") else (" (pending)" if h["status"] == "pending" else "")
        label = f"{h['name']}, {h['university']}{mark}"
        rows.append([Btn(label if len(label) <= 48 else label[:47] + "…", callback_data=cb("p", h["id"]))])
    return rows


def public_keyboard(view: dict, staff: bool = False, openalex: bool = False) -> Markup:
    pid = view["id"]
    tracked = {t["track"]: t["tid"] for t in view["tracked"]}
    rows = []
    track_row = []
    for code, label in (("M", "Master's"), ("D", "Doctorate")):
        if code in tracked:
            track_row.append(Btn(f"Open my {label} card", callback_data=cb("c", tracked[code])))
        else:
            track_row.append(Btn(f"Track for {label}", callback_data=cb("t", pid, code)))
    rows.append(track_row)
    if view["status"] == "approved":
        rows.append(
            [
                Btn("Suggest a correction", callback_data=cb("e", pid)),
                Btn("Report a problem", callback_data=cb("rp", pid)),
            ]
        )
        if staff and openalex:
            if view.get("openalex_id"):
                rows.append(
                    [
                        Btn("Refresh from OpenAlex", callback_data=cb("oar", pid)),
                        Btn("Unlink OpenAlex", callback_data=cb("oau", pid)),
                    ]
                )
            else:
                rows.append([Btn("Link OpenAlex author", callback_data=cb("oa", pid))])
    return Markup(rows)


def digest_buttons(profs: list[Professor], today) -> list[list[Btn]]:
    """One row per professor: open the card, plus a quick action when a reminder is due."""
    rows = []
    for p in profs:
        label = button_label(p, 26)
        row = [Btn(label, callback_data=cb("c", p.tid))]
        if p.reminder_state(today) in {"due", "overdue"}:
            row += [
                Btn("+3d", callback_data=cb("ds", p.tid, 3)),
                Btn("Followed up", callback_data=cb("dd", p.tid)),
            ]
        rows.append(row)
    return rows


def program_label(g: dict) -> str:
    when = f", {g['deadline'].isoformat()}" if g.get("deadline") else ""
    mark = " (pending)" if g["status"] == "pending" else ""
    text = f"{g['name']} {g['intake']}".strip() + when + mark
    return text if len(text) <= 48 else text[:47] + "…"


def program_menu(p: Professor, programs: list[dict]) -> Markup:
    """Pick the program a tracked professor belongs to."""
    t = p.tid
    rows = [[Btn(program_label(g), callback_data=cb("pl", t, g["id"]))] for g in programs]
    rows.append([Btn("Not listed? Add the program", callback_data=cb("pa", t))])
    if p.gid:
        rows.append([Btn("Unlink the program", callback_data=cb("pl", t, 0))])
    rows.append([Btn("< Back", callback_data=cb("m", "main", t))])
    return Markup(rows)


def program_hits(programs: list[dict]) -> list[list[Btn]]:
    return [[Btn(program_label(g), callback_data=cb("g", g["id"]))] for g in programs]


def program_keyboard(view: dict) -> Markup:
    gid = view["id"]
    rows = []
    if view["status"] == "approved":
        rows.append(
            [
                Btn("Suggest a correction", callback_data=cb("ge", gid)),
                Btn("Report a problem", callback_data=cb("gr", gid)),
            ]
        )
    rows.append([Btn("Professors here", callback_data=cb("uv", view["university_id"]))])
    return Markup(rows)
