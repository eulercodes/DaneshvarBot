"""/export and /import."""

from __future__ import annotations

import asyncio
import io
import logging

from telegram import Update

from .. import ical, transfer
from .common import Ctx, guarded, reply, svc
from .moderation import announce_submission

log = logging.getLogger(__name__)


@guarded
async def export_cmd(update: Update, context: Ctx, user):
    s = svc(context)
    profs = await s.repo.list_trackings(user.id, user.scoring_weights)
    if not profs:
        await reply(update, "You are not tracking anyone yet, so there is nothing to export.")
        return
    today = s.today_for(user).isoformat()
    if context.args and context.args[0].lower() == "csv":
        data, name = transfer.export_csv(profs), f"daneshvar-{today}.csv"
    else:
        data = await asyncio.to_thread(transfer.export_xlsx, profs)
        name = f"daneshvar-{today}.xlsx"
    await update.effective_message.reply_document(
        io.BytesIO(data),
        filename=name,
        caption=f"{len(profs)} professors. Private notes are included, so keep this file to yourself. "
        "You can open it in Excel or Google Sheets, and /import it again later.",
    )


@guarded
async def import_cmd(update: Update, context: Ctx, user):
    context.user_data["awaiting_import"] = True
    await reply(
        update,
        "Send me your file as the next message (.xlsx or .csv, up to 2 MB, 500 rows).\n\n"
        'It should follow the Daneshvar sheet layout: a "Master\'s" and/or "Doctorate\'s" tab with a '
        "header row containing Professor Name and University. From Google Sheets use File > Download > "
        "Microsoft Excel.\n\n"
        "Professors already in the shared catalog are linked to you. New ones are sent to moderators "
        "for review and stay visible only to you until approved. Your private columns (notes, dates, "
        "statuses) stay private. Send /cancel to stop.",
    )


@guarded
async def on_document(update: Update, context: Ctx, user):
    if not context.user_data.pop("awaiting_import", False):
        await reply(update, "Send /import first if you want to import a file.")
        return
    s = svc(context)
    doc = update.effective_message.document
    if doc.file_size and doc.file_size > transfer.MAX_BYTES:
        await reply(update, "That file is too large (limit 2 MB).")
        return
    await reply(update, "Reading your file...")
    tg_file = await doc.get_file()
    content = bytes(await tg_file.download_as_bytearray())
    rows = await asyncio.to_thread(transfer.parse_file, doc.file_name or "", content)
    report = await transfer.apply_import(s.repo, user, rows, s.config.max_pending_per_user)
    await reply(update, report.summary() + "\n\nOpen /list to see them.")
    if report.submitted and not user.is_staff:
        await announce_submission(context, f"batch of {report.submitted} professors")
    log.info("Import by user %s: %d linked, %d submitted", user.id, report.linked, report.submitted)


@guarded
async def cancel_cmd(update: Update, context: Ctx, user):
    context.user_data.pop("awaiting_import", None)
    context.user_data.pop("awaiting_find", None)
    context.user_data.pop("note_for", None)
    await reply(update, "Cancelled.")


@guarded
async def calendar_cmd(update: Update, context: Ctx, user):
    s = svc(context)
    profs = await s.repo.list_trackings(user.id, user.scoring_weights)
    text, count = ical.build_ics(profs, s.today_for(user))
    if not count:
        await reply(update, "You have no upcoming deadlines or reminders to export yet.")
        return
    await update.effective_message.reply_document(
        io.BytesIO(text.encode("utf-8")),
        filename="daneshvar-calendar.ics",
        caption=f"{count} upcoming deadline and reminder dates. Open the file to add them to your calendar app. "
        "It is a snapshot: send /calendar again after your dates change.",
    )
