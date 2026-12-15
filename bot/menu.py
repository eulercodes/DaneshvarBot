"""The persistent reply keyboard that makes the bot feel like an app."""

from __future__ import annotations

from telegram import ReplyKeyboardMarkup

LABELS = ("Today", "My list", "Find", "Add", "Stats", "Help")
PATTERN = r"^(Today|My list|Find|Add|Stats|Help)$"


def keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        [["Today", "My list"], ["Find", "Add"], ["Stats", "Help"]],
        resize_keyboard=True,
        is_persistent=True,
        input_field_placeholder="Search with Find, or tap a button",
    )
