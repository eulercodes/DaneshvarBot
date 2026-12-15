<p align="center">
  <img src="assets/banner.png" alt="Daneshvar: Telegram bot for grad applications" width="100%">
</p>

<p align="center">
  <a href="https://github.com/eulercodes/DaneshvarBot/actions/workflows/ci.yml"><img src="https://github.com/eulercodes/DaneshvarBot/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-3776AB.svg" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/PostgreSQL-14%2B-336791.svg" alt="PostgreSQL 14+">
</p>

# Daneshvar Bot

**A shared catalog of professors, plus a private tracker for your own grad applications, all inside
Telegram.**

*Daneshvar* (دانشور) means scholar in Persian. Applying for a Master's or PhD means researching dozens
of professors, emailing them, remembering who replied, and chasing deadlines. Every applicant repeats
the same research. Daneshvar splits the problem in two:

| Shared with everyone (reviewed) | Private to you |
| --- | --- |
| Universities and professors: name, department, research area, profile links, metrics, funding facts, verified public emails | Who you picked, priority, fit score, who you contacted and when, replies, reminders, notes, deadlines, application status |

You search the catalog, tap **Track**, and from then on the bot keeps your private pipeline and nudges
you every morning. When you add a professor nobody had listed, moderators review it and then it helps
the next applicant too.

- **Sign up in one tap.** Message the bot, agree to the rules, start using it. No sheet, no Google account.
- **Private by construction.** Your tracking data is stored per user, and every query is scoped to you in SQL.
  Tests deliberately try to break this. See [docs/PRIVACY.md](docs/PRIVACY.md).
- **Quality control.** New professors, universities and corrections wait in a moderator queue. Emails become
  public only after a moderator verifies them against a source page.
- **Open data, no scraping of Google Scholar.** h-index, citations and top papers come from OpenAlex once a
  moderator links the right author. `/fetch` prefills a professor from a public faculty page, politely
  and within robots.txt. See [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md).
- **Deadlines entered once.** Programs live in the shared catalog with their official deadline and requirements.
  Link one to a professor and the deadline shows up on your card, your digest and your calendar file.
- **Feels like an app.** Menu buttons, a getting-started checklist, one-tap undo, quick actions on the digest, and
  `/calendar` to put deadlines in your phone's calendar.
- **Fast updates.** Tap *Contacted*, *Reply > Positive*, *Reminder > In 7 days*. Dates, follow-up counts and
  statuses fill themselves in.
- **A digest that matters.** One morning message with overdue reminders, closing deadlines and silent
  professors. Quiet on days when nothing needs you.
- **Your data stays yours.** `/export` downloads xlsx or csv. `/import` brings in a Daneshvar sheet.
  `/delete_account` erases everything.
- **Small and self-hosted.** About 60 MB of RAM for the bot, PostgreSQL alongside, runs on a small VPS.

## How it looks

```
You:   /find vlsi germany
Bot:   2 matches. Tap one to see it or track it.
       [Dr. Ada Lovelace, Technical University of Munich]

You:   (taps, then "Track for Master's")
Bot:   Dr. Ada Lovelace  Associate Professor
       Technical University of Munich, Germany
       Application: Researching · Not contacted yet
       [Contacted] [Sent follow-up] [Reply >] [Reminder >] [Priority >] [Application >]

(a week later, 08:00)
Bot:   Daneshvar digest  Wed 16 Dec
       Overdue reminders (1)
       Dr. Ada Lovelace, TU Munich (since 2026-12-15)
       Deadlines soon (1)
       Prof. Example, ETH Zurich: 5d
```

## Quick start

You need Docker, a Telegram account, and a server (your laptop works to try it).

1. **Create the bot** with [@BotFather](https://t.me/BotFather) and copy the token
   ([details](docs/TELEGRAM_BOT_SETUP.md)).
2. **Get your Telegram id** from [@userinfobot](https://t.me/userinfobot). You will be the first admin.
3. **Configure and run:**

   ```bash
   git clone https://github.com/eulercodes/DaneshvarBot.git
   cd DaneshvarBot
   cp .env.example .env
   # edit .env: TELEGRAM_BOT_TOKEN, ADMIN_USER_IDS, POSTGRES_PASSWORD
   docker compose up -d --build
   ```

4. **Open your bot** in Telegram and send `/start`. Add a professor with `/add`, approve it with `/queue`.

Without Docker: install PostgreSQL, `pip install -r requirements.txt`, set `DATABASE_URL`, run
`python -m bot`. Check your setup any time with `python -m bot.doctor`. Full guide:
[docs/SETUP.md](docs/SETUP.md).

## Commands

| Command | What it does |
| --- | --- |
| `/find <text>` | Search the catalog by name, university, country or topic |
| `/add` | Add a professor the catalog does not have (goes to review) |
| `/fetch <link>` | Prefill a professor from their public faculty page |
| `/list`, `/top`, `/deadlines` | Your professors by status, best score, upcoming deadline |
| `/today`, `/stats` | What needs attention now; pipeline overview |
| `/calendar`, `/catalog`, `/checklist` | Calendar file of your dates; catalog numbers; getting-started steps |
| `/programs <text>`, `/addprogram` | Search degree programs and deadlines; add one for everyone |
| `/uni <text>` | Professors at a university |
| `/export [csv]`, `/import` | Download or bring in your data |
| `/weights` | Tune how scores are calculated |
| `/digest`, `/timezone` | Daily digest settings |
| `/privacy`, `/delete_account` | What is stored; erase everything |
| `/queue` | Moderators: review submissions |
| `/promote`, `/demote`, `/ban`, `/unban`, `/staff` | Admins: manage moderators and accounts |

Full reference: [docs/COMMANDS.md](docs/COMMANDS.md).

> Looking for the Google Sheets edition? It lives on the [`sheets-version` branch](https://github.com/eulercodes/DaneshvarBot/tree/sheets-version).

## Documentation

| | |
| --- | --- |
| [Setup guide](docs/SETUP.md) | From zero to a working bot |
| [Telegram bot setup](docs/TELEGRAM_BOT_SETUP.md) | BotFather, token, profile picture |
| [Deployment](docs/DEPLOYMENT.md) | Docker, systemd, backups, small servers, proxies |
| [Commands](docs/COMMANDS.md) | Every command and button |
| [Moderation](docs/MODERATION.md) | Roles, the review queue, email verification, abuse limits |
| [Data model](docs/DATA_MODEL.md) | Public catalog vs private tracker, tables |
| [Data sources](docs/DATA_SOURCES.md) | OpenAlex metrics, reading faculty pages, safety rules |
| [Import and export](docs/IMPORT_EXPORT.md) | File format, what happens to your rows |
| [Architecture](docs/ARCHITECTURE.md) | How the code is organised |
| [Privacy](docs/PRIVACY.md) | Who can see what |
| [FAQ](docs/FAQ.md), [Troubleshooting](docs/TROUBLESHOOTING.md) | Common questions and fixes |
| [Roadmap](docs/ROADMAP.md), [Maintainers](docs/MAINTAINERS.md) | What is planned; releases and repo settings |

## Limits to know about

- The bot does not scrape Google Scholar. Scholarly metrics come from OpenAlex (open data) and, for
  anything else, from corrections with a source link that moderators check. It reads a faculty page only when a
  user or moderator gives it a link, and it obeys robots.txt.
- Email drafts are templates for you to personalise and send yourself. The bot never sends email.
- Moderators review through the bot and cannot browse users' private tracking. Whoever runs the server
  and database could technically read everything, so only use a bot run by someone you trust, or run
  your own.

## Contributing

Issues and pull requests are welcome. Start with [CONTRIBUTING.md](CONTRIBUTING.md). Tests run against a
real PostgreSQL and need no Telegram token.

## License

[MIT](LICENSE) &copy; 2026 Ehsan Asgharzadeh
