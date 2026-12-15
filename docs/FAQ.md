# FAQ

**Can other users see my notes and statuses?**
No. They are in your private tracking, scoped to your account. Only the shared facts about a professor are
public. See [PRIVACY.md](PRIVACY.md).

**Why do my new professors need approval?**
Everyone relies on the shared catalog, so wrong or duplicate entries would hurt everyone. Until approval an
entry is usable by you (you can track it and get reminders) but invisible to others.

**How long does approval take?**
It depends on the moderators of the bot you use. If you run the bot yourself, you are the moderator.

**Why was my entry rejected?**
You get a reason (duplicate, incorrect information, out of scope, spam). Anything you tracked privately
stays in your list. Fix the problem and add it again, or `/find` the existing entry and track that.

**Why can't I see a professor's email?**
Emails are public only after a moderator verifies them against a source page. Suggest the email with a
source link through *Suggest a correction*.

**Where do deadlines come from?**
From the shared programs catalog. Someone adds a program with its deadline and the official page that states it, a moderator
checks it, and then everyone who links that program to a professor sees the deadline. You can always set your own deadline on a
professor card, which takes priority over the program's.

**The deadline looks wrong or out of date.**
Open the program (`/programs`), tap *Suggest a correction*, choose *Application deadline*, and send the new date with a link
to the official page.

**Can I track the same professor for Master's and PhD?**
Yes. Each degree is tracked separately.

**Does it fetch citations or Google Scholar data?**
Not from Google Scholar, which has no supported API and forbids scraping. Moderators can link a professor to
their OpenAlex record, and the bot then keeps h-index, citations and top papers fresh from that open source.
Numbers are labelled with their source and date, and usually differ from Scholar's. Anyone can still
suggest metrics with a source link. See [DATA_SOURCES.md](DATA_SOURCES.md).

**Does it send emails to professors?**
Never. It produces drafts for you to personalise and send from your own email.

**I used the spreadsheet version. Can I move over?**
Yes. Download your sheet as xlsx and send it with `/import`. See [IMPORT_EXPORT.md](IMPORT_EXPORT.md).

**Can I use it as a group, for example a study group?**
Everyone has a private tracker but shares the catalog, so a group naturally benefits from each other's
additions. Shared boards are on the [roadmap](ROADMAP.md).

**Does it support Persian or other languages?**
The interface is English for now. Names, notes and universities in any language work. Persian translation is
on the [roadmap](ROADMAP.md).

**How do I run my own copy?**
[SETUP.md](SETUP.md). You become the admin and decide who may sign up.

**Where do I report a bug?**
[Open an issue](https://github.com/eulercodes/DaneshvarBot/issues/new/choose). Security problems go through
the private advisory link in [SECURITY.md](../SECURITY.md).

**Where is the Google Sheets version?**
On the [`sheets-version` branch](https://github.com/eulercodes/DaneshvarBot/tree/sheets-version) (release v0.1.0). It is no longer developed. To move your data to the current version, download your sheet as xlsx and use `/import`, see [IMPORT_EXPORT.md](IMPORT_EXPORT.md).
