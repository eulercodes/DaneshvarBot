# Security policy

## Supported versions

Only the latest release receives fixes.

## Reporting a vulnerability

Please do **not** open a public issue. Use GitHub's private reporting:
<https://github.com/eulercodes/DaneshvarBot/security/advisories/new>

Include what you found, how to reproduce it, and the impact you expect. You can expect a first
reply within a week.

## What the bot protects, and what it relies on

- **Private tracking is scoped by user in SQL.** Every query on private rows includes the owner's id, so
  tampered buttons cannot reach someone else's data. Tests attack this on purpose and are mutation-checked.
- **Review before publish.** Pending entries are visible only to their creator and the users tracking them.
  Emails are public only after a moderator verifies a source.
- **Untrusted input.** Text is escaped on display, links must be http or https, files are size and row
  limited, and exported cells are stored as text so they cannot run as spreadsheet formulas.
- **Server-side request forgery is blocked.** Users can give the bot links, so the fetcher accepts only public
  http(s) hosts, resolves each host once and connects to that checked address, re-checks every redirect,
  refuses IP literals, credentials and odd ports, honours robots.txt, and caps time, size and rate. Tests
  cover each rule and are mutation-checked.
- **Secrets are never logged.** Bot tokens and database passwords are redacted from log output, and
  configuration objects hide the database URL in their repr.
- **Access control.** `ALLOWED_USER_IDS` makes a private bot; `MAX_USERS`, `SUBMISSION_DAILY_LIMIT` and
  `MAX_PENDING_PER_USER` bound a public one; admins can ban accounts.
- **Not encrypted at rest.** Whoever can read the database can read every user's private tracking. Restrict
  database access, encrypt disks and backups, and use a dedicated database user for the bot.
