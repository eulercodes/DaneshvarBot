# FAQ

**Do I need the Apps Script?**
No. The bot works with the plain Google Sheet. The script adds optional in-sheet helpers.

**Can I use my own sheet instead of the template?**
Yes, if it has `Master's` and/or `Doctorate's` tabs, a header row containing `Professor Name`, and
the required columns listed in [SHEET_SCHEMA.md](SHEET_SCHEMA.md). `/connect` tells you what is
missing.

**Does it fetch citations or Google Scholar data?**
No. Google Scholar has no supported API and scraping it is unreliable and against its terms. Enter
numbers by hand, or fill them from a licensed or public source such as Semantic Scholar in your own
tooling. The bot reads whatever is in the sheet.

**Does it send emails to professors?**
Never. It produces drafts for you to personalise and send from your own email.

**Can two people share one sheet?**
Yes. Both connect the same link. Both get digests. Avoid editing the same row at the same moment.

**Why a service account instead of "Sign in with Google"?**
It keeps the bot small and simple: no web server, no OAuth redirect, no stored user tokens. The
trade-off is that users share the sheet with the bot's email. See [PRIVACY.md](PRIVACY.md).

**Can I change the 7 day reminder default?**
The Contacted and Follow-up buttons use 7 days (`DEFAULT_REMINDER_DAYS` in `bot/actions.py`). Use
the Reminder button for other intervals.

**Does it support Persian or other languages?**
The interface is English for now. Names, notes and universities in any language work fine. Persian
translation is on the [roadmap](ROADMAP.md).

**Is it free to run?**
Telegram and the Google Sheets API are free for this usage. You only pay if you rent a server.

**Where do I report a bug?**
[Open an issue](https://github.com/eulercodes/DaneshvarBot/issues/new/choose). Security problems go
through the private advisory link in [SECURITY.md](../SECURITY.md).
