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

Tests need PostgreSQL but no Telegram token. Create a throwaway database and point the tests at it:

```bash
createdb daneshvar_test
export DATABASE_URL_TEST=postgresql://localhost/daneshvar_test
make test
```

Without `DATABASE_URL_TEST`, the database tests are skipped (CI always runs them). Tests truncate the
tables, so never point them at real data.

## Where things live

| Change | File |
| --- | --- |
| What a button changes | `bot/actions.py` (pure functions, easiest to test) |
| SQL and privacy rules | `bot/repo.py`, `bot/migrations/` |
| Messages and cards | `bot/formatting.py`, `bot/digest.py` |
| Commands and buttons | `bot/handlers/`, `bot/keyboards.py` |
| Import and export format | `bot/transfer.py` (must match `template/Daneshvar.xlsx`; a test enforces it) |

More detail in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Guidelines

- Keep memory low. The bot is meant to run on very small servers. Avoid heavy dependencies and
  avoid holding sheet data longer than the cache TTL.
- Every query on `trackings` must filter by `user_id`, and every new public-facing read must respect
  `status` and email verification. Add a cross-user test for anything new.
- Anything that fetches a URL a user supplied must go through `bot/pagefetch.py`. Never call `httpx` on user input directly.
- Schema changes go in a new numbered migration. Never edit a released one.
- Add a test with every behaviour change. Run `make lint` before pushing.
- Use realistic but fake data in tests and screenshots. No real professors, emails or tokens.
- Update `CHANGELOG.md` under `[Unreleased]`.

## Pull requests

Open an issue first for large changes. Keep PRs focused, and describe what you tested.
