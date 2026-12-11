# Troubleshooting

Start with `python -m bot.doctor` (or `docker compose exec bot python -m bot.doctor`). It checks the
configuration, the database connection and migrations.

| Symptom | Cause and fix |
| --- | --- |
| `Configuration error: TELEGRAM_BOT_TOKEN is not set` | Fill in `.env`, or export the variable |
| `DATABASE_URL is not set` | Set it, for example `postgresql://daneshvar:pw@localhost:5432/daneshvar` |
| `ADMIN_USER_IDS is empty` | Add at least one Telegram id. Get yours from @userinfobot |
| `cannot connect to the database` | Check the URL, that PostgreSQL is running, and that the user may create tables |
| "Please send /start first" | Accept the rules after `/start`. Commands need an accepted account |
| "Moderators only" or "Admins only" | You are not staff. An admin runs `/promote <your id>` |
| "Your account is suspended" | An admin banned the account. Contact them |
| "waiting for review" when adding | You reached `MAX_PENDING_PER_USER`. Wait for moderators, or ask an admin to raise it |
| "submission limit" | `SUBMISSION_DAILY_LIMIT` reached for 24 hours |
| My professor is missing from `/find` | It may be pending (only you see it, marked pending), rejected, or spelled differently. Try fewer words |
| Moderators get no notices | Set `MOD_CHAT_ID` and make sure the bot is a member of that chat |
| No digest arrives | `/digest` shows the state. Digests are only sent when something needs action. Check `/timezone` and try `/today` |
| Import says "no Master's or Doctorate's tab" | Tab names must be exactly `Master's` or `Doctorate's`, with a header row containing Professor Name and University |
| Import skipped rows | The reply lists each with a reason (missing name or university, review limit) |
| `Conflict: terminated by other getUpdates request` | Two copies of the bot use the same token. Stop one |
| Bot cannot reach Telegram | Set `TELEGRAM_PROXY_URL` |
| "Telegram rejected that message" | The message was edited elsewhere or is too old. Send the command again |

Still stuck? Open an issue with the doctor output and relevant log lines. Tokens and database passwords are
redacted from logs, but check before pasting.
