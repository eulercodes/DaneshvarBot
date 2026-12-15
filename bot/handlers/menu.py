"""The persistent menu keyboard and its button routing."""

from __future__ import annotations

from telegram import ReplyKeyboardRemove, Update

from .. import menu
from . import browse, onboarding
from .common import Ctx, guarded, reply


@guarded
async def menu_cmd(update: Update, context: Ctx, user):
    await reply(update, "Menu buttons are on. /hidemenu removes them.", reply_markup=menu.keyboard())


@guarded
async def hidemenu_cmd(update: Update, context: Ctx, user):
    await reply(update, "Menu buttons hidden. /menu brings them back.", reply_markup=ReplyKeyboardRemove())


@guarded
async def menu_router(update: Update, context: Ctx, user):
    """Run the command behind a menu button. ('Add' starts its own conversation.)"""
    label = (update.effective_message.text or "").strip()
    context.user_data.pop("awaiting_find", None)
    context.user_data.pop("note_for", None)
    if label == "Find":
        context.user_data["awaiting_find"] = True
        await reply(update, "What do you want to search for? Send a name, university, country or topic.")
        return
    handlers = {
        "Today": browse.today_cmd,
        "My list": browse.list_cmd,
        "Stats": browse.stats_cmd,
        "Help": onboarding.help_cmd,
    }
    command = handlers.get(label)
    if command is not None:  # 'Add' is handled by the /add conversation, which is registered first
        await command.__wrapped__(update, context, user)  # already inside the guard
