"""Every button the bot can render must be routed to a handler."""

import re

from telegram.ext import CallbackQueryHandler, ConversationHandler

from bot import keyboards as K
from bot import schema as S
from bot.app import RedactTokens, build_application
from bot.config import Config
from bot.models import Professor


def _patterns(app):
    out = []
    for handlers in app.handlers.values():
        for h in handlers:
            if isinstance(h, CallbackQueryHandler):
                out.append(h.pattern)
            if isinstance(h, ConversationHandler):
                for state in h.states.values():
                    out += [x.pattern for x in state if isinstance(x, CallbackQueryHandler)]
    return out


def test_all_card_buttons_are_routed(tmp_path):
    cfg = Config(token="1:x", service_account_info={"client_email": "a@b"}, database_path=tmp_path / "t.db")
    app = build_application(cfg)
    patterns = _patterns(app)
    prof = Professor("D", 117, {S.COL_NAME: "Dr. Test", S.COL_UNIVERSITY: "U"})
    keyboards = [K.card_keyboard(prof)] + [
        K.menu_keyboard(m, prof) for m in ("reply", "rem", "prio", "app", "draft")
    ]
    keyboards.append(K.list_keyboard([prof], "wait", 0, 3))
    seen = 0
    for kb in keyboards:
        for row in kb.inline_keyboard:
            for btn in row:
                data = btn.callback_data
                assert len(data.encode()) <= 64
                assert any(p.match(data) for p in patterns), f"unrouted callback: {data}"
                seen += 1
    assert seen > 30


def test_token_redaction():
    import logging

    rec = logging.LogRecord(
        "x",
        logging.INFO,
        "",
        0,
        "POST https://api.telegram.org/bot123456789:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdef123/getUpdates",
        None,
        None,
    )
    RedactTokens().filter(rec)
    assert "ABCDEFGHIJ" not in rec.msg and "<token>" in rec.msg
    assert re.search(r"getUpdates", rec.msg)
