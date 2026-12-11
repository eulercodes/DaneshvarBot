# Setup guide

About 15 minutes.

## What you need

- A Telegram account
- A machine that stays online: a small VPS, a home server, or your laptop to try it
- Docker (recommended), or Python 3.11+ and PostgreSQL 14+

## 1. Create the Telegram bot

Follow [TELEGRAM_BOT_SETUP.md](TELEGRAM_BOT_SETUP.md). You end with a token like `123456789:AA...`.
Treat it like a password.

## 2. Find your Telegram id

Message [@userinfobot](https://t.me/userinfobot). The number it replies with goes into `ADMIN_USER_IDS`.
Admins can approve submissions and appoint moderators. At least one is required because every new
professor, university and correction is reviewed before it becomes public.

## 3a. Docker

```bash
git clone https://github.com/eulercodes/DaneshvarBot.git
cd DaneshvarBot
cp .env.example .env
```

Edit `.env`: set `TELEGRAM_BOT_TOKEN`, `ADMIN_USER_IDS` and `POSTGRES_PASSWORD` (choose a long random
value). Then:

```bash
docker compose up -d --build
docker compose logs -f bot
```

The bot creates its tables on first start. You should see `Database migrated: [1]`.

## 3b. Without Docker

```bash
sudo apt install postgresql
sudo -u postgres psql -c "CREATE USER daneshvar WITH PASSWORD 'choose-a-password';"
sudo -u postgres psql -c "CREATE DATABASE daneshvar OWNER daneshvar;"

python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env     # set TELEGRAM_BOT_TOKEN, DATABASE_URL, ADMIN_USER_IDS
set -a; source .env; set +a
python -m bot.doctor     # checks configuration and the database
python -m bot
```

## 4. First run

1. Open your bot in Telegram and send `/start`. Read and accept the rules.
2. `/add` a professor and walk through the questions. As an admin your entries are approved
   immediately.
3. From another account, `/find` that professor and tap **Track**. This is what your users will see.
4. As a regular user `/add` something new, then approve it from your admin account with `/queue`.

## 5. Choose how open the bot is

- **Private (friends only):** set `ALLOWED_USER_IDS=111,222` in `.env`.
- **Public:** leave it empty. Consider `MAX_USERS`, and read [MODERATION.md](MODERATION.md) first. Appoint a
  couple of moderators with `/promote <id or @username>` so the queue does not depend on you alone.
- Optional: put the bot in a moderators' group and set `MOD_CHAT_ID` to get "new submission waiting"
  notices.

## 6. Keep it running and backed up

See [DEPLOYMENT.md](DEPLOYMENT.md). Back up the PostgreSQL database; it holds everything.

## Coming from the spreadsheet version (v0.1)

Download your Google Sheet as xlsx (File > Download > Microsoft Excel) and send it to the bot with
`/import`. See [IMPORT_EXPORT.md](IMPORT_EXPORT.md).
