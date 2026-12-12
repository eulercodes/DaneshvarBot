# Architecture

```mermaid
flowchart LR
    U[Telegram users] -->|commands, buttons, files| H[handlers]
    H --> A[actions<br/>pure status logic]
    H --> R[Repo<br/>repo.py]
    R --> DB[(PostgreSQL)]
    J[Digest scheduler] --> R
    J --> D[digest.py]
    J -->|daily message| U
    M[Moderators] -->|/queue| H
```

## Design principles

1. **Public facts and private tracking never mix.** Catalog tables (`universities`, `professors`) hold shared,
   reviewed facts. `trackings` holds one user's private state. Every query on `trackings` includes the
   user id in its `WHERE` clause.
2. **Review before publish.** User submissions are `pending` and visible only to their creator until a
   moderator approves them. Emails become public only when verified against a source.
3. **Small footprint.** Long polling, a pool of at most 4 connections, no background workers beyond one
   scheduled job per user. About 60 MB for the bot.
4. **Pure logic where it matters.** Status transitions, scoring and the digest take plain objects and
   return plain results, so they are tested without Telegram or a database.
5. **Fail safe.** Buttons carry only ids that are re-checked against the tapping user, user text is
   escaped on display and neutralised on export, errors become short human messages.

## Modules

| Module | Role |
| --- | --- |
| `bot/__main__.py` | Entry point |
| `bot/app.py` | Handler wiring, command list, log redaction, pool lifecycle |
| `bot/config.py` | Environment configuration |
| `bot/db.py` | Connection pool and the migration runner |
| `bot/migrations/` | Numbered SQL migrations |
| `bot/repo.py` | All SQL: users, catalog search and submission, trackings, moderation, change requests, audit |
| `bot/colmap.py` | Maps workbook-style column names to database columns for tracked professors |
| `bot/models.py` | `Professor` (a tracked professor as a flat record), date parsing, derived states |
| `bot/actions.py` | Button to change functions (pure) |
| `bot/scoring.py` | Overall score, priority, weights |
| `bot/digest.py`, `bot/formatting.py`, `bot/emailtpl.py` | Digest, cards, email templates |
| `bot/transfer.py` | xlsx and csv import and export |
| `bot/openalex.py`, `bot/enrich.py` | OpenAlex client (parsing, ranking, polite requests) and the link and refresh logic |
| `bot/pagefetch.py`, `bot/pageparse.py` | Hardened fetching of public pages (address checks, robots.txt) and best-effort profile extraction |
| `bot/validation.py`, `bot/text.py` | Input validation and name normalisation |
| `bot/keyboards.py` | Inline keyboards and compact callback data |
| `bot/scheduler.py` | Per-user daily digest jobs |
| `bot/handlers/` | `onboarding`, `browse`, `catalog`, `add`, `card`, `moderation`, `data`, `common` |
| `bot/doctor.py` | Setup check (`python -m bot.doctor`) |

## Request path

A button tap such as `a:ct:123` goes to `card.action_cb`. The `guard` decorator checks the allow-list,
rate limit, ban and consent, and loads the user. The handler fetches tracking 123 **for that user**
(`WHERE t.user_id = %s AND t.id = 123`); if it is not theirs there is simply no row. `actions.contacted`
computes the changes, `repo.update_tracking` writes them, and the card is re-rendered.

## Testing

Tests run against a real PostgreSQL (`DATABASE_URL_TEST`), because the privacy and moderation rules live
in SQL. They include cross-user attack tests, and the privacy tests are mutation-checked: removing the
user filter from a query makes them fail. Handler tests drive the real handlers with mocked Telegram
objects, and a wiring test asserts every button the bot can render is routed to a handler.

## Adding a feature

- **A new button:** add its cell changes to `bot/actions.py`, a button in `bot/keyboards.py`, a route in
  `bot/app.py`, and a test. `tests/test_wiring.py` fails if a button has no handler.
- **A new tracked field:** add a column in a new migration, an entry in `bot/colmap.py`, and it flows into
  cards, import and export.
- **A new public field:** migration, `PUBLIC` in `bot/colmap.py`, `V.EDITABLE` in `bot/validation.py` and the
  field map in `repo.queue_item`, so it can be corrected through review.
