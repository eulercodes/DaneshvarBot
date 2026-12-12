> **Legacy edition.** This branch is the Google Sheets version (v0.1.x) and is no longer developed. The maintained PostgreSQL version is on [`main`](https://github.com/eulercodes/DaneshvarBot).

<p align="center">
  <img src="assets/banner.png" alt="Daneshvar: Telegram bot for grad applications" width="100%">
</p>

<p align="center">
  <a href="https://github.com/eulercodes/DaneshvarBot/actions/workflows/ci.yml"><img src="https://github.com/eulercodes/DaneshvarBot/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-3776AB.svg" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/memory-~60%20MB-2ea44f.svg" alt="About 60 MB idle">
</p>

# Daneshvar Bot

**Track professors, outreach and deadlines for Master's and PhD applications from Telegram, in
your own Google Sheet.**

*Daneshvar* (دانشور) means scholar in Persian. Applying abroad means juggling dozens of
professors: who you emailed, who replied, who to follow up with, which deadline is next. A
spreadsheet holds all of that, but a 70-column sheet is painful to update from your phone and
easy to forget about. Daneshvar Bot gives the sheet a chat interface and a daily nudge.

- **You own your data.** Everything lives in your Google Sheet. The bot stores only your Telegram
  id and the sheet id.
- **Fast updates.** Tap *Contacted*, *Reply > Positive*, *Reminder > In 7 days*. The bot fills in
  dates, follow-up counts and statuses for you.
- **A digest that matters.** One morning message with overdue reminders, closing deadlines and
  professors who have not replied. Silent on days when nothing needs you.
- **Built for CE and EE applicants**, but the fields work for any engineering or science field.
- **Tiny and self-hosted.** About 60 MB of RAM at idle, no database server, runs on a small VPS.
- **Multi-user.** Run it privately for yourself, or let a whole study group connect their own sheets.

## How it looks

```
You:   /add
Bot:   Which track is this professor for?   [Master's] [Doctorate]
...
Bot:   Added.
       Dr. Sample Professor  Associate Professor
       Technical University of Munich, Germany
       Master's · EE · Embedded Systems
       Application: Researching
       Not contacted yet
       [Contacted] [Sent follow-up] [Reply >] [Reminder >] [Priority >] [Application >]

(a week later, 08:00)
Bot:   Daneshvar digest  Wed 09 Dec
       Overdue reminders (1)
       Dr. Sample Professor, TU Munich (since 2026-12-02)
       Deadlines soon (1)
       Prof. Example, ETH Zurich: 5d
```

## Quick start

You need: a Telegram account, a Google account, and somewhere to run a Python program
(your laptop is fine to try it).

1. **Create the bot** with [@BotFather](https://t.me/BotFather) and copy the token.
   See [docs/TELEGRAM_BOT_SETUP.md](docs/TELEGRAM_BOT_SETUP.md).
2. **Create a Google service account** and download its JSON key.
   See [docs/GOOGLE_SHEETS_SETUP.md](docs/GOOGLE_SHEETS_SETUP.md).
3. **Configure and run:**

   ```bash
   git clone https://github.com/eulercodes/DaneshvarBot.git
   cd DaneshvarBot
   python -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   cp .env.example .env          # fill in TELEGRAM_BOT_TOKEN and the JSON path
   python -m bot
   ```

   Or with Docker: `docker compose up -d` (see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)).
4. **Get the sheet:** upload [`template/Daneshvar.xlsx`](template/Daneshvar.xlsx) to Google Drive,
   open it, and choose *File > Save as Google Sheets*. Share it with the service account email
   as **Editor**.
5. **Talk to your bot:** send `/start`, then paste your sheet link.

Check your setup any time with `python -m bot.doctor <sheet link>`.

## Commands

| Command | What it does |
| --- | --- |
| `/add` | Add a professor in a few taps |
| `/find <text>` | Search name, university, country, area, keywords |
| `/list` | Browse: all, selected, not contacted, waiting, reminders, positive, deadlines |
| `/top` | Best matches by the sheet's Overall Score |
| `/today` | What needs attention right now |
| `/deadlines` | Upcoming application deadlines |
| `/stats` | Pipeline overview |
| `/digest [on\|off\|HH:MM]` | Daily digest settings |
| `/timezone <Region/City>` | For example `/timezone Asia/Tehran` |
| `/connect`, `/disconnect`, `/privacy` | Link, unlink and data information |

Full reference: [docs/COMMANDS.md](docs/COMMANDS.md).

## The sheet

The bot works with the **Daneshvar workbook** in [`template/`](template/): a Master's tab, a
Doctorate's tab, a dashboard and a scoring configuration. It scores each professor from research
fit, paper relevance, citations, funding and communication status. The bot reads those scores and
writes only the input cells, never your formulas. It finds columns by header name, so you can
reorder or add your own columns freely. Details in [docs/SHEET_SCHEMA.md](docs/SHEET_SCHEMA.md).

The optional Apps Script (`template/Daneshvar.gs`) adds duplicate checks, URL cleanup and reminder
lists inside Google Sheets. The bot does not need it.

## Documentation

| | |
| --- | --- |
| [Setup guide](docs/SETUP.md) | The whole path from zero to a working bot |
| [Telegram bot setup](docs/TELEGRAM_BOT_SETUP.md) | BotFather, token, profile picture |
| [Google Sheets setup](docs/GOOGLE_SHEETS_SETUP.md) | Service account, template, sharing |
| [Deployment](docs/DEPLOYMENT.md) | Docker, systemd, low-memory servers, proxies |
| [Commands](docs/COMMANDS.md) | Every command and button |
| [Sheet schema](docs/SHEET_SCHEMA.md) | Columns the bot reads and writes |
| [Architecture](docs/ARCHITECTURE.md) | How the code is organised |
| [Privacy](docs/PRIVACY.md) | What is stored and where |
| [FAQ](docs/FAQ.md) and [Troubleshooting](docs/TROUBLESHOOTING.md) | Common questions and fixes |
| [Roadmap](docs/ROADMAP.md) | What is planned |
| [Maintainers](docs/MAINTAINERS.md) | Releases and repository settings |

## Hosting it for others

Leave `ALLOWED_USER_IDS` empty and the bot is public: each person sends `/start` and connects
their own sheet, shared with your service account. Use `MAX_USERS` to cap usage. Read
[SECURITY.md](SECURITY.md) first: one service account can read every sheet shared with it, so
protect your server and use a dedicated Google Cloud project. For friends only, set
`ALLOWED_USER_IDS` instead.

## Limits to know about

- The bot does not scrape Google Scholar or university pages. Citation numbers are entered by you
  or by your own tooling. This keeps the bot reliable and within website rules.
- Email drafts are templates for you to personalise and send yourself. The bot never sends email.
- A tab has 300 pre-built rows. See the schema doc to extend it.

## Contributing

Issues and pull requests are welcome. Start with [CONTRIBUTING.md](CONTRIBUTING.md). The test
suite runs without a Telegram token or Google account.

## License

[MIT](LICENSE) &copy; 2026 Ehsan Asgharzadeh
