# Troubleshooting

Start with `python -m bot.doctor "<sheet link>"`. It checks credentials, access and columns.

| Symptom | Cause and fix |
| --- | --- |
| `Configuration error: TELEGRAM_BOT_TOKEN is not set` | Fill in `.env`, or export the variable |
| `Service account file not found` | Set `GOOGLE_SERVICE_ACCOUNT_JSON` to the key path, or paste the JSON into `GOOGLE_SERVICE_ACCOUNT_INFO` |
| "I cannot open that sheet" | Share the sheet with the service account email as **Editor**. Check the Google Sheets API is enabled in the project |
| "has no Master's or Doctorate's tab" | You connected the `.xlsx` or a different file. Use the native Google Sheet made from the template |
| "tab is missing columns: ..." | A required header was renamed or deleted. Restore it, see [SHEET_SCHEMA.md](SHEET_SCHEMA.md) |
| "no empty rows left" | All 300 pre-built rows are used. Insert rows above the last row and copy formulas down |
| "That row changed since the message was sent" | You sorted or edited the sheet. Open the professor again with `/find` |
| "Google is rate limiting requests" | Wait a minute. Raise `CACHE_TTL_SECONDS` if it keeps happening |
| No digest arrives | `/digest` shows the state. Digests are only sent when something needs action. Check `/timezone`. Check `/today` works |
| Dates look wrong or reminders never fire | Date columns must hold real dates (`yyyy-mm-dd`). Text that cannot be parsed is ignored |
| `Conflict: terminated by other getUpdates request` | Two copies of the bot are running with the same token. Stop one |
| Bot cannot reach Telegram | Set `TELEGRAM_PROXY_URL` |
| Buttons say "Telegram rejected that message" | The message was edited elsewhere or is too old. Send the command again |

Still stuck? Open an issue with the doctor output and relevant log lines (tokens are redacted, but
check before pasting, and never paste your service account JSON).
