# Prayer bot

A Telegram Mini App where people keep their own prayer requests. They can add
and view requests, and other users can't see them. FastAPI and SQLite run the
backend, and the page is in [`frontend/prayer-bot`](../../frontend/prayer-bot).

## Run it

You need [uv](https://docs.astral.sh/uv/) and Node.js. From this folder:

```bash
cp .env.example .env                                          # then add your bot token to .env
(cd ../../frontend/prayer-bot && npm ci && npm run build)     # build the page
uv run --env-file .env fastapi run                            # http://localhost:8000
```

In a normal browser the page only says to open it from Telegram, because
Telegram provides the sign-in.

## Try it in Telegram

1. Create a bot with [@BotFather](https://t.me/BotFather) and put its token in `.env`.
2. Give the server a public HTTPS address, through hosting or a tunnel.
3. In BotFather, set the bot's **menu button** to that address. A keyboard button
   won't work, because Telegram sends no user details with it.

## Work on it

- Tests: `uv run pytest`. They use a made-up token, so no bot is needed.
- Live reload: run `uv run --env-file .env fastapi dev` here and `npm run dev` in
  the frontend folder, which passes `/api` calls on to this server.

## How sign-in works

Telegram signs the user's details with the bot token. `telegram_auth.py` checks that
signature on every request and refuses sign-ins older than 24 hours, so there are no
passwords and nobody can pretend to be another user.
