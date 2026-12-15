"""Every button the bot can render must be routed to a handler."""

import logging

from telegram.ext import CallbackQueryHandler, ConversationHandler

from bot import keyboards as K
from bot.app import RedactSecrets, build_application
from bot.config import Config
from bot.handlers import moderation
from bot.models import Professor
from bot.repo import QueueItem


def _patterns(app):
    out = []
    for handlers in app.handlers.values():
        for h in handlers:
            if isinstance(h, CallbackQueryHandler):
                out.append(h.pattern)
            if isinstance(h, ConversationHandler):
                for entry in h.entry_points:
                    if isinstance(entry, CallbackQueryHandler):
                        out.append(entry.pattern)
                for state in h.states.values():
                    out += [x.pattern for x in state if isinstance(x, CallbackQueryHandler)]
    return out


def test_all_buttons_are_routed():
    cfg = Config(token="1:x", database_url="postgresql://x", admin_ids=frozenset({1}))
    patterns = _patterns(build_application(cfg))
    prof = Professor("D", 1234567, {"Professor Name": "Dr. Test"}, pid=987654)
    view = {"id": 987654, "status": "approved", "tracked": [{"track": "M", "tid": 5}]}
    keyboards = [K.card_keyboard(prof), K.public_keyboard(view), K.public_keyboard({**view, "tracked": []})]
    keyboards += [
        K.public_keyboard(view, staff=True, openalex=True),
        K.public_keyboard({**view, "openalex_id": "A1"}, staff=True, openalex=True),
    ]
    keyboards += [K.menu_keyboard(m, prof) for m in ("reply", "rem", "prio", "app", "draft", "del")]
    keyboards.append(K.card_keyboard(prof, undo=True))
    keyboards.append(
        K.Markup(
            K.digest_buttons(
                [
                    Professor(
                        "M",
                        8,
                        {
                            "Professor Name": "N",
                            "Professor Email": "",
                            "Reminder Needed": "Yes",
                            "Reminder Date": "2020-01-01",
                        },
                    )
                ],
                __import__("datetime").date(2026, 12, 9),
            )
        )
    )
    keyboards.append(K.list_keyboard([prof], "wait", 0, 3))
    keyboards.append(
        K.Markup(
            K.hit_buttons([{"id": 7, "name": "N", "university": "U", "status": "pending", "tracked": []}])
        )
    )
    for kind, extra in (
        (
            "p",
            {
                "email": "a@b.c",
                "university_status": "pending",
                "colleagues": 0,
                "name": "N",
                "university": "U",
                "country": "C",
                "submitter": 1,
                "submitter_name": "x",
            },
        ),
        ("u", {"name": "N", "country": "C", "submitter": 1, "submitter_name": "x"}),
        (
            "c",
            {
                "entity": "professor",
                "field": None,
                "professor": "P",
                "university": "U",
                "reason": "r",
                "submitter": 1,
                "submitter_name": "x",
            },
        ),
        (
            "c",
            {
                "entity": "professor",
                "field": "h",
                "professor": "P",
                "university": "U",
                "new_value": "3",
                "submitter": 1,
                "submitter_name": "x",
            },
        ),
    ):
        item = QueueItem(kind, 99, extra)
        keyboards.append(moderation.item_keyboard(item))
        moderation.render_item(item, 3)
    for kind, extra in (
        (
            "g",
            {
                "name": "MSc EE",
                "track": "M",
                "intake": "Fall 2027",
                "university": "U",
                "country": "C",
                "university_status": "pending",
                "deadline": __import__("datetime").date(2027, 1, 15),
                "deadline_source_url": "https://x.edu/d",
                "url": "https://x.edu/p",
                "language_test": "IELTS 6.5",
                "requirements": "GPA 3.0",
                "submitter": 1,
                "submitter_name": "x",
            },
        ),
        (
            "c",
            {
                "entity": "program",
                "field": "deadline",
                "subject": "MSc EE",
                "professor": "MSc EE",
                "university": "U",
                "new_value": "2027-02-01",
                "old_value": "2027-01-15",
                "source_url": "https://x.edu/d",
                "submitter": 1,
                "submitter_name": "x",
            },
        ),
        (
            "c",
            {
                "entity": "program",
                "field": None,
                "subject": "MSc EE",
                "professor": "MSc EE",
                "university": "U",
                "reason": "wrong",
                "submitter": 1,
                "submitter_name": "x",
            },
        ),
    ):
        item = QueueItem(kind, 99, extra)
        keyboards.append(moderation.item_keyboard(item))
        moderation.render_item(item, 3)
    view_g = {"id": 5, "status": "approved", "university_id": 7}
    keyboards += [K.program_keyboard(view_g), K.program_keyboard({**view_g, "status": "pending"})]
    keyboards.append(
        K.program_menu(
            prof, [{"id": 3, "name": "MSc EE", "intake": "Fall 2027", "status": "approved", "deadline": None}]
        )
    )
    keyboards.append(K.program_menu(Professor("M", 4, {"Professor Name": "N"}, gid=3), []))
    keyboards.append(
        K.Markup(
            K.program_hits([{"id": 3, "name": "MSc", "intake": "", "status": "pending", "deadline": None}])
        )
    )
    keyboards.append(moderation.reason_keyboard("g", 99))
    keyboards.append(moderation.reason_keyboard("p", 99))
    keyboards.append(K.Markup([[K.Btn("Use these details in /add", callback_data="fa:go")]]))
    seen = 0
    for kb in keyboards:
        for row in kb.inline_keyboard:
            for btn in row:
                data = btn.callback_data
                assert len(data.encode()) <= 64
                assert any(p.match(data) for p in patterns), f"unrouted callback: {data}"
                seen += 1
    assert seen > 40


def test_secret_redaction():
    rec = logging.LogRecord(
        "x",
        logging.INFO,
        "",
        0,
        "POST https://api.telegram.org/bot123456789:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdef123/getUpdates db=postgresql://bot:s3cr3t@db/x",
        None,
        None,
    )
    RedactSecrets().filter(rec)
    assert "ABCDEFGHIJ" not in rec.msg and "s3cr3t" not in rec.msg and "getUpdates" in rec.msg
