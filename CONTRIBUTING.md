# Contributing

Thanks for helping other applicants. Small fixes and big ideas are both welcome.

## Quick start

```bash
git clone https://github.com/eulercodes/DaneshvarBot.git
cd DaneshvarBot
python -m venv .venv && source .venv/bin/activate
make install
make test
make lint
```

You do **not** need a Telegram token or Google account to run the tests. They use an in-memory
fake sheet built from the real template's headers.

## Where things live

| Change | File |
| --- | --- |
| What a button does to the sheet | `bot/actions.py` (pure functions, easiest to test) |
| Sheet reading, writing, row lookup | `bot/sheets.py` |
| Messages and cards | `bot/formatting.py`, `bot/digest.py` |
| Commands and buttons | `bot/handlers/`, `bot/keyboards.py` |
| Column names | `bot/schema.py` (must match `template/Daneshvar.xlsx`; a test enforces it) |

More detail in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Guidelines

- Keep memory low. The bot is meant to run on very small servers. Avoid heavy dependencies and
  avoid holding sheet data longer than the cache TTL.
- Never write to formula columns. Only input cells.
- Look up columns by header name, never by position.
- Add a test with every behaviour change. Run `make lint` before pushing.
- Use realistic but fake data in tests and screenshots. No real professors, emails or tokens.
- Update `CHANGELOG.md` under `[Unreleased]`.

## Pull requests

Open an issue first for large changes. Keep PRs focused, and describe what you tested.
