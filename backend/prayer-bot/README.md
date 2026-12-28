# Prayer bot

A Telegram Mini App for prayer requests. People can add, edit and delete their
own requests, and choose who sees each one: only themselves, or everyone using the
bot, with or without their name. FastAPI and SQLite run the backend, and the page
is in [`frontend/prayer-bot`](../../frontend/prayer-bot).

## Run it

You need [uv](https://docs.astral.sh/uv/) and Node.js.

1. Build the page. In `frontend/prayer-bot`, run:
   ```
   npm ci
   npm run build
   ```
2. In this folder, copy `.env.example` to a new file named `.env`, and put your bot
   token in it.
3. In this folder, run:
   ```
   uv run --env-file .env fastapi run
   ```

The page is now at http://localhost:8000. In a normal browser it only says to open
it from Telegram, because Telegram provides the sign-in.

## Try it in Telegram

1. Create a bot by sending `/newbot` to [@BotFather](https://t.me/BotFather). Put its
   token in `.env`.
2. Give the server a public HTTPS address. For a quick test, install
   [cloudflared](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)
   and run `cloudflared tunnel --url http://localhost:8000`. The address changes each
   time you run it.
3. Send `/setmenubutton` to BotFather, pick your bot, and send the address and a button
   name. A keyboard button won't work, because Telegram sends no user details with it.
4. Open your bot's chat and tap the button beside the message box.

On phones the page opens as a half-height panel. Telegram Desktop always uses a
separate window.

## Work on it

- Tests: `uv run pytest`. They use a made-up token, so no bot is needed.
- Live reload: run `uv run --env-file .env fastapi dev` here and `npm run dev` in
  the frontend folder, which passes `/api` calls on to this server.

## How sign-in works

Telegram signs the user's details with the bot token. `telegram_auth.py` checks that
signature on every request and refuses sign-ins older than 24 hours, so there are no
passwords and nobody can pretend to be another user.

"Only me" and "Hide my name" apply to other users. Whoever runs the bot can still read
everything in the database file.
