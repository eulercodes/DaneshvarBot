# Deployment

The bot uses long polling, so it needs **no open ports, domain or HTTPS**. It makes outbound
connections to Telegram and to PostgreSQL. The bot itself uses about 60 MB of RAM at idle; PostgreSQL
runs next to it.

## Docker Compose (recommended)

```bash
cp .env.example .env     # set TELEGRAM_BOT_TOKEN, ADMIN_USER_IDS, POSTGRES_PASSWORD
docker compose up -d --build
docker compose logs -f bot
```

`docker-compose.yml` starts PostgreSQL 16 with small-server settings (32 MB shared buffers, 20
connections, 200 MB cap) and the bot (150 MB cap, a quarter core). The bot waits for the database to be
healthy and applies migrations on start.

Pre-built images are published to `ghcr.io/eulercodes/daneshvarbot` for each release tag.

## systemd (bot) with an existing PostgreSQL

```ini
# /etc/systemd/system/daneshvar.service
[Unit]
Description=Daneshvar Bot
After=network-online.target postgresql.service
Wants=network-online.target

[Service]
User=daneshvar
WorkingDirectory=/opt/DaneshvarBot
EnvironmentFile=/opt/DaneshvarBot/.env
ExecStart=/opt/DaneshvarBot/.venv/bin/python -m bot
Restart=always
RestartSec=5
MemoryMax=200M
NoNewPrivileges=true

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload && sudo systemctl enable --now daneshvar
journalctl -u daneshvar -f
```

Keep `.env` readable only by the service user (`chmod 600`).

## Managed PostgreSQL

Any PostgreSQL 14+ works. Put its URL in `DATABASE_URL` (add `?sslmode=require` for hosted databases).
The bot needs permission to create tables on first run. Keep `DB_POOL_MAX` small (default 4).

## Backups

The database is the only state. Back it up on a schedule:

```bash
docker compose exec -T db pg_dump -U daneshvar daneshvar | gzip > daneshvar-$(date +%F).sql.gz
```

Test a restore occasionally. Treat backups as sensitive: they contain every user's private tracking data.

## Updating

```bash
git pull
docker compose up -d --build
```

Read `CHANGELOG.md` first. Migrations are applied automatically and are never edited after release; new
changes arrive as new numbered files in `bot/migrations/`.

## Small servers

- Run exactly one bot instance. Two instances polling one token fight each other.
- Keep `DB_POOL_MAX` at 4 or lower.
- Digests are sent per user at their chosen time, one query each. They are cheap.

## Proxies and blocked networks

Set `TELEGRAM_PROXY_URL` (see [TELEGRAM_BOT_SETUP.md](TELEGRAM_BOT_SETUP.md)).
