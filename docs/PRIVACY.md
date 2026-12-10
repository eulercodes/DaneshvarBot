# Privacy

## What the bot server stores

In a small SQLite file (`DATABASE_PATH`):

- Your Telegram user id and chat id
- The id of your Google Sheet
- Your timezone and digest settings

## What it does not store

Professor names, emails, notes, scores and everything else in your sheet. The bot reads these when
you use a command (and for your daily digest), keeps them in memory for up to `CACHE_TTL_SECONDS`,
and does not write them to disk or logs.

## Logs

Logs contain event types and error messages. Telegram tokens are redacted automatically. Message
text and sheet contents are not logged.

## Who can see your sheet

You, anyone you share it with, and the bot's Google service account. In a hosted (public) bot, the
person running the server controls that service account and could technically read every sheet
shared with it. Only connect a sheet to a bot run by someone you trust, or run your own copy.

## Deleting your data

Send `/disconnect`. This removes your row from the database and stops your digest. Your sheet is not
touched. To fully cut access, also remove the service account from the sheet's sharing settings.

## Third parties

Telegram carries your messages. Google hosts your sheet. The bot calls no other service. It does
not scrape websites and does not send email.
