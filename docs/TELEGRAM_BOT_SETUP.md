# Telegram bot setup

## Create the bot

1. Open [@BotFather](https://t.me/BotFather) in Telegram.
2. Send `/newbot`.
3. Choose a display name, for example `Daneshvar`.
4. Choose a username that ends in `bot`, for example `MyDaneshvarBot`.
5. BotFather replies with a token. Put it in `.env` as `TELEGRAM_BOT_TOKEN`.

If the token leaks, send `/revoke` to BotFather to issue a new one.

## Make it look good (optional)

In BotFather:

- `/setuserpic` and upload `assets/logo.png`
- `/setdescription` for the text new users see, for example:
  *A shared catalog of professors and a private tracker for your grad applications, with daily reminders.*
- `/setabouttext` for the short profile line

The bot registers its own command list when it starts, so you do not need `/setcommands`.

## Private or public (details in MODERATION.md)

- **Private:** set `ALLOWED_USER_IDS=<your id>[,<friend id>]` in `.env`. Everyone else gets a
  polite "this bot is private" message. Admins are always allowed.
- **Public:** leave it empty. Consider `MAX_USERS` to cap growth. Read [MODERATION.md](MODERATION.md)
  and [SECURITY.md](../SECURITY.md).

## Telegram blocked where you live

Set `TELEGRAM_PROXY_URL` in `.env`, for example `socks5://127.0.0.1:1080` or
`http://proxy.example:3128`. Both polling and message sending use it. For SOCKS proxies install
`pip install "httpx[socks]"`.
