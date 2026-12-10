# Security policy

## Supported versions

Only the latest release receives fixes.

## Reporting a vulnerability

Please do **not** open a public issue. Use GitHub's private reporting:
<https://github.com/eulercodes/DaneshvarBot/security/advisories/new>

Include what you found, how to reproduce it, and the impact you expect. You can expect a first
reply within a week.

## What the bot protects, and what it relies on

- **Spreadsheet data stays in the user's sheet.** The bot stores only Telegram user id, chat id,
  sheet id, timezone and digest time.
- **Formula injection is blocked.** Text typed into the bot is written to the sheet with a leading
  apostrophe when it starts with `=`, `+`, `-` or `@`.
- **Secrets are never logged.** Bot tokens are redacted from log output and the service account
  JSON is excluded from config reprs.
- **Access control.** Set `ALLOWED_USER_IDS` for a private bot; set `MAX_USERS` to cap a public one.
- **One service account serves all users.** Anyone who can read your server's environment or
  `service_account.json` can read every sheet shared with it. Protect the host accordingly, use a
  dedicated Google Cloud project, and never reuse that service account for anything else.
