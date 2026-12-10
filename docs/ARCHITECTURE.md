# Architecture

```mermaid
flowchart LR
    U[Telegram user] -->|commands, buttons| H[handlers]
    H --> A[actions<br/>pure status logic]
    H --> T[Tracker<br/>sheets.py]
    T -->|batched read / write| G[(User's Google Sheet)]
    H --> S[(SQLite<br/>user id, sheet id, settings)]
    J[Digest scheduler] --> T
    J --> D[digest.py]
    J -->|daily message| U
```

## Design principles

1. **The sheet is the source of truth.** The bot keeps no professor data. It reads on demand,
   caches for a few seconds, and writes input cells only.
2. **Small footprint.** One batched read per tab, one batched write per action, polling instead of
   webhooks, SQLite instead of a database server. Idles around 60 MB.
3. **Header names, not positions.** Users can reorder and extend the sheet.
4. **Pure logic where it matters.** Status transitions and the digest take plain objects and return
   plain results, so they are tested without Telegram or Google.
5. **Fail safe.** Moved rows are detected, formulas are never written, user text cannot become a
   formula, and every handler turns errors into a short human message.

## Modules

| Module | Role |
| --- | --- |
| `bot/__main__.py` | Entry point: load config, build app, poll |
| `bot/app.py` | Handler wiring, logging with token redaction, command list |
| `bot/config.py` | Environment configuration |
| `bot/store.py` | SQLite: users, sheet ids, timezone, digest settings |
| `bot/services.py` | Google client, per-user tracker cache, rate limiting, timezone helpers |
| `bot/sheets.py` | `SheetBackend` protocol, gspread backend, `Tracker` (read, find free row, update, add), formula-injection guard |
| `bot/schema.py` | Column names and status vocabularies |
| `bot/models.py` | `Professor`, date parsing, derived states (reminder, deadline, ages) |
| `bot/actions.py` | Button to cell-change functions |
| `bot/digest.py` | Builds and renders the daily digest |
| `bot/formatting.py` | HTML cards, stats, escaping, message chunking |
| `bot/emailtpl.py` | Email draft templates |
| `bot/keyboards.py` | Inline keyboards and compact callback data |
| `bot/scheduler.py` | Per-user daily digest jobs |
| `bot/handlers/` | `onboarding`, `add` (conversation), `browse`, `card` |
| `bot/doctor.py` | CLI setup checker |

## Callback data

Telegram limits callback data to 64 bytes, so buttons carry `a:<action>:<track>:<row>:<key>[:<arg>]`.
`key` is a 6 character hash of name and university. Before writing, the bot re-reads the row and
compares the hash. A mismatch raises `RowMovedError`.

## Testing

`tests/conftest.py` builds a fake spreadsheet from the real template's headers, so tests cover the
true column set. Handler tests drive the actual handler functions with mocked Telegram objects.
`tests/test_wiring.py` asserts every button the bot can render matches a registered handler pattern.

## Adding a feature

- A new button: add the cell changes to `bot/actions.py`, a button in `bot/keyboards.py`, a test,
  and (if it has a new callback shape) check `test_wiring.py` still passes.
- A new column: add the constant to `bot/schema.py`, add it to the template, and rely on
  `tests/test_schema.py` to keep them aligned.
- A new storage backend (for example Airtable): implement `titles`, `read`, `write` from
  `SheetBackend`.
