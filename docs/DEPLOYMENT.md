# Deployment

The bot uses long polling, so it needs **no open ports, domain or HTTPS**. It only makes outbound
connections to Telegram and Google.

Measured at roughly 60 MB of RAM at idle on Python 3.12. Docker and systemd examples below cap it
well under 250 MB.

## Docker (recommended)

```bash
cp .env.example .env              # fill in the token
# put service_account.json in the project folder
docker compose up -d --build
docker compose logs -f
```

`docker-compose.yml` mounts `./data` (the small SQLite file) and the key file read-only, limits
memory to 200 MB and CPU to a quarter core.

Pre-built images are published to `ghcr.io/eulercodes/daneshvarbot` for each release tag.

## systemd

```ini
# /etc/systemd/system/daneshvar.service
[Unit]
Description=Daneshvar Bot
After=network-online.target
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
sudo systemctl daemon-reload
sudo systemctl enable --now daneshvar
journalctl -u daneshvar -f
```

Keep `.env` and `service_account.json` readable only by the service user (`chmod 600`).

## Small servers

- Run exactly one instance. Two instances polling the same token fight each other.
- Keep `CACHE_TTL_SECONDS` at 30 or higher to limit Google calls and CPU.
- The digest job reads each user's sheet once per day.
- Memory grows slightly per active user (a few kilobytes of cached rows, bounded to 64 users in
  the in-memory cache).

## Proxies and blocked networks

Set `TELEGRAM_PROXY_URL`. See [TELEGRAM_BOT_SETUP.md](TELEGRAM_BOT_SETUP.md).

## Updating

```bash
git pull
docker compose up -d --build        # or: pip install -r requirements.txt && restart the service
```

Read `CHANGELOG.md` first. User data is in `data/daneshvar.db`.

## Backups

Back up `data/daneshvar.db` if you like, but it only maps users to sheet ids and settings. Losing it
means users send `/start` and paste their sheet link again. Their professor data is safe in their
sheets.
