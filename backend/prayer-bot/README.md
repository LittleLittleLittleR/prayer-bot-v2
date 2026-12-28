# Prayer bot

A Telegram Mini App for prayer requests. People can add, edit and delete their
own requests, and choose who sees each one: only themselves, or everyone using the
bot, with or without their name. The backend uses FastAPI and Postgres, and the page
is in [`frontend/prayer-bot`](../../frontend/prayer-bot).

## Put it online

It runs on the free plans of [Vercel](https://vercel.com) and
[Neon](https://neon.com), which stores the requests.

1. Create a bot by sending `/newbot` to [@BotFather](https://t.me/BotFather), and keep
   its token private.
2. In Vercel, [import this repository](https://vercel.com/new). Set **Root Directory** to
   `backend/prayer-bot`, and add an environment variable named `TELEGRAM_BOT_TOKEN`
   with the token, for the **Production** environment only. Then deploy.
3. In the project's **Storage** tab, create a Neon database on the free plan, in
   Singapore, and connect it to the project for **Production** only. Otherwise, code
   from unmerged branches could change real requests. This adds `DATABASE_URL`.
   Redeploy so that the app can use it. Until then, the page won't open.
4. Send `/setmenubutton` to BotFather, pick your bot, and send the project's
   `https://….vercel.app` address and a button name. A keyboard button won't work,
   because Telegram sends no user details with it.
5. Open your bot's chat and tap the button beside the message box.

After that, every merge into `main` updates the bot. `vercel.json` holds the build
settings. On phones the page opens as a half-height panel. Telegram Desktop always
uses a separate window.

## Run it on your computer

You need [uv](https://docs.astral.sh/uv/), Node.js and a Postgres database, such as a
second free Neon project. Don't use the live one, so that tests can't change real
requests.

1. In `frontend/prayer-bot`, run:
   ```
   npm ci
   npm run build
   ```
2. In this folder, copy `.env.example` to a new file named `.env`, and fill it in.
3. In this folder, run:
   ```
   uv run --env-file .env fastapi run
   ```

The page is now at http://localhost:8000. In a normal browser it only says to open
it from Telegram, because Telegram provides the sign-in.

## Work on it

- Tests: `uv run pytest`. They use a made-up token and start their own temporary
  database, so they need no setup.
- Live reload: run `uv run --env-file .env fastapi dev` here and `npm run dev` in
  the frontend folder, which passes `/api` calls on to this server.

## How sign-in works

Telegram signs the user's details with the bot token. `telegram_auth.py` checks that
signature on every request and refuses sign-ins older than 24 hours, so there are no
passwords and nobody can pretend to be another user.

"Only me" and "Hide my name" apply to other users. Whoever runs the bot can still read
everything in the database.
