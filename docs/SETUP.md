# Setup guide

This walks the whole path from nothing to a working bot. It takes about 20 minutes.

## What you need

- A Telegram account
- A Google account
- Python 3.11+ (or Docker) on any machine that can stay online. A small VPS is enough.

## 1. Create the Telegram bot

Follow [TELEGRAM_BOT_SETUP.md](TELEGRAM_BOT_SETUP.md). You end with a token like
`123456789:AA...`. Treat it like a password.

## 2. Create the Google service account

Follow [GOOGLE_SHEETS_SETUP.md](GOOGLE_SHEETS_SETUP.md). You end with a JSON key file and an email
address like `daneshvar@your-project.iam.gserviceaccount.com`.

## 3. Install and configure

```bash
git clone https://github.com/eulercodes/DaneshvarBot.git
cd DaneshvarBot
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env`:

```
TELEGRAM_BOT_TOKEN=123456789:AA...
GOOGLE_SERVICE_ACCOUNT_JSON=service_account.json
```

Put the downloaded key next to it as `service_account.json`.

For a **private** bot (just you), also set `ALLOWED_USER_IDS` to your Telegram numeric id. You can
find it by messaging [@userinfobot](https://t.me/userinfobot).

## 4. Prepare your sheet

1. Upload `template/Daneshvar.xlsx` to Google Drive.
2. Open it and choose **File > Save as Google Sheets**. The bot cannot read `.xlsx` files, only
   native Google Sheets.
3. Click **Share** and add the service account email as **Editor**.
4. Copy the sheet URL.

## 5. Check the connection

```bash
python -m bot.doctor "https://docs.google.com/spreadsheets/d/<id>/edit"
```

Expected output ends with `OK: sheet is readable and has the columns the bot needs.`

## 6. Run

```bash
python -m bot
```

Open your bot in Telegram, send `/start`, and paste the sheet link. Then try `/add`.

To keep it running after you close the terminal, use Docker or systemd:
[DEPLOYMENT.md](DEPLOYMENT.md).

## 7. Optional: Apps Script

`template/Daneshvar.gs` adds in-sheet helpers (duplicate checks, URL cleanup). Instructions are in
`template/README.txt`. The bot works without it.

## Next steps

- Fill in the Scoring Configuration box on the Read Me tab so scores reflect your priorities.
- Set your timezone and digest time: `/timezone Asia/Tehran`, `/digest 08:30`.
- Invite friends: see "Hosting it for others" in the README.
