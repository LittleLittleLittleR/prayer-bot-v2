# Prayer bot

How to set up the prayer bot and develop it. To see what the app does, read the
[main README](../../README.md). This folder holds the backend, which uses FastAPI and
Postgres. The page is in [`frontend/prayer-bot`](../../frontend/prayer-bot).

- [Put it online](#put-it-online)
- [Backups](#backups)
- [Run it on your computer](#run-it-on-your-computer)
- [Work on it](#work-on-it)
- [How the code is laid out](#how-the-code-is-laid-out)
- [API](#api)
- [Database](#database)
- [How sign-in works](#how-sign-in-works)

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
   from unmerged branches could change real requests. If Neon offers **Auth**, turn it
   off, because the app doesn't use it. Connecting adds `DATABASE_URL`. Redeploy so that
   the app can use it. Until then, the page won't open.
4. Send `/setmenubutton` to BotFather, pick your bot, and send the project's
   `https://….vercel.app` address and a button name. Use the short address under
   **Domains** in Vercel. Longer ones can stay on an old deployment. A keyboard
   button won't work, because Telegram sends no user details with it.
5. Turn on [backups](#backups).
6. Open your bot's chat and tap the button beside the message box.

After that, every merge into `main` updates the bot. `vercel.json` holds the build
settings. Vercel may also deploy other branches, but those copies won't open, because
they have no token or database. On phones the page opens as a half-height panel.
Telegram Desktop always uses a separate window.

If something is wrong:

| What you see | What to check |
| --- | --- |
| The page doesn't open at all | `DATABASE_URL` is set for Production, and you redeployed after adding it |
| "Something went wrong" | `TELEGRAM_BOT_TOKEN` is set for Production, and you redeployed after adding it |
| "Your session has ended", even after reopening | The token belongs to the same bot that you opened |

## Backups

Updating or redeploying the app doesn't touch the saved requests, because they are in
Neon and not in Vercel. Two things protect them from mistakes and lost databases:

- **Neon** can take the database back to any moment in the last 6 hours, on its free
  plan.
- **A nightly backup** copies every table to a private Vercel Blob store, soon after 3 AM
  Singapore time. The newest 30 copies are kept.

Backups hold everyone's requests, including "Only me" ones, so keep them private. Never
add one to this repository. A deleted request stays in older backups until they are
replaced, after about 30 days.

### Turn them on

1. In the project's **Storage** tab, choose **Create Storage**, then **Blob**. Set the
   access to **Private**, because this can't be changed later. Connect it to the project
   for **Production** only.
2. In the project's environment variables, add `CRON_SECRET` for **Production** only. Use
   a random password of 32 letters and numbers, and don't share it. It stops other people
   from starting backups.
3. Redeploy.
4. Under **Observability**, open **Schedules**, select `nightly-backup` and click **Run
   Schedule**. A new file should appear in the store's `backups` folder.

Vercel doesn't try again or tell you when a backup fails, so look at that page now and
then. Vercel Schedules are still in beta.

### Bring requests back

If the mistake was in the last 6 hours, use **Backup & Restore** in Neon first. It loses
the least. Otherwise, use a backup. Anything added or edited since that backup will be
missing, and requests deleted since then will come back. So will people who were removed
from groups.

1. Download a file from the `backups` folder in the Blob store.
2. Create a new, empty Neon database, and put its address in `.env` as `DATABASE_URL`.
   Don't connect it to the app yet.
3. In this folder, run this with the name of your file:
   ```
   uv run --env-file .env restore.py backup.json
   ```
   It adds everything or nothing, and refuses a database that already holds anything, so don't open
   the app with it first.
   Check that the number it prints looks right.
4. In Vercel, disconnect the old database, connect the new one for **Production** only,
   and redeploy. Keep the old one until you have checked the app.
5. Put your test database's address back in `.env`, so that local work can't touch the
   live requests. Delete the downloaded file.

## Run it on your computer

You need [uv](https://docs.astral.sh/uv/), Node.js 22.13 or newer, and a Postgres
database, such as a second free Neon project. Don't use the live one, so that trying
things out can't change real requests. uv installs the right Python for you.

1. In `frontend/prayer-bot`, run:
   ```
   npm ci
   npm run build
   ```
2. In this folder, copy `.env.example` to a new file named `.env`, and fill it in. Use
   the token of a second bot, not the live one. Never commit this file.
3. In this folder, run:
   ```
   uv run --env-file .env fastapi run
   ```

The page is now at http://localhost:8000. In a normal browser it only says to open
it from Telegram, because Telegram provides the sign-in.

### Try it in Telegram

Telegram only opens `https` addresses, so your computer needs a temporary public one.
Use any tunnel tool that gives port 8000 an `https` address. Send that address to
BotFather with `/setmenubutton` for your second bot, then open that bot. Its token must
be the one in your `.env`. After changing the page, run `npm run build` again. Close
the tunnel when you finish, because anyone with the address can reach your computer's
copy of the app.

## Work on it

- **Tests:** run `uv run pytest`. They use a made-up token and start their own temporary
  database, so they need no setup. They need Python 3.12, because `pgserver`, which
  starts that database, has no builds for newer versions. `.python-version` makes uv
  choose 3.12.
- **Live reload:** run `uv run --env-file .env fastapi dev` here and `npm run dev` in
  the frontend folder, then open http://localhost:5173. That server passes `/api` calls
  on to this one.
- **Before you merge:** wait for the checks on the pull request to pass, because a merge
  into `main` updates the bot. They run the tests here, and `npm run lint` and
  `npm run build` in the frontend folder. See
  [`test.yml`](../../.github/workflows/test.yml).

## How the code is laid out

| File | What it does |
| --- | --- |
| `main.py` | The API routes and the rules for valid input. It also serves the built page |
| `groups.py` | The routes and rules for groups |
| `prayers.py` | Praying for a request, by a tap, written words or a voice recording |
| `follows.py` | Following a request, and posting and deleting updates on one |
| `limits.py` | How many requests, updates and prayers one person can send |
| `telegram_auth.py` | Checks Telegram's signature and works out who the user is |
| `telegram_notify.py` | Calls Telegram, for example to tell someone their request was prayed for |
| `database.py` | Creates the tables and opens database connections |
| `backup.py` | Saves a copy of every table |
| `restore.py` | Puts a copy into an empty database |
| `tests/test_prayer_requests.py` | Tests the API, including who can see and change what |
| `tests/test_prayers.py` | Tests "I prayed" and its message, with a fake Telegram server |
| `tests/test_personal_prayers.py` | Tests written and voice prayers, and that they stay anonymous |
| `tests/test_follows.py` | Tests who gets an update, and that people who can no longer see a request don't |
| `tests/test_limits.py` | Tests the limits, also with many calls at once |
| `tests/test_groups.py` | Tests who can change a group and see its requests |
| `tests/test_data_safety.py` | Tests backups, and that updates keep saved requests |
| `dist/` | The built page. `npm run build` creates it, and Git ignores it |

To add a feature, work in this order:

1. **Data:** if it needs a new table, add it in `database.py`, and add its name to
   `TABLES` there so that it is backed up. `create_tables` runs each time the server
   starts, but `CREATE TABLE IF NOT EXISTS` skips a table that already exists. So add a
   new column to `NEW_COLUMNS` instead, with a `DEFAULT`. Don't
   remove or rename columns or tables that hold data. Run a backup before you merge.
2. **API:** add a route in `main.py`, above the line that serves the page. Give it a
   `user: User` parameter so that only signed-in users can call it. In changes to a
   request, check `user_id` so that people can only change their own.
3. **Tests:** cover what should work, and what other users must not see or do.
4. **Page:** add the call in `api.ts`, then the button or view. See the
   [page's guide](../../frontend/prayer-bot/README.md).

## API

| Route | What it does |
| --- | --- |
| `GET /api/prayer-requests` | Lists the user's own requests, newest first |
| `GET /api/prayer-requests/public` | Lists the 100 newest shared requests |
| `GET /api/prayer-requests/followed` | Lists the requests that the user follows and can still see |
| `POST /api/prayer-requests` | Adds a request |
| `PUT /api/prayer-requests/{id}` | Replaces one of the user's own requests |
| `DELETE /api/prayer-requests/{id}` | Deletes one of the user's own requests, with its prayers, followers and updates |
| `POST /api/prayer-requests/{id}/prayers` | Records that the user prayed for someone's shared request. With a `text` of up to 2,000 characters, also sends it to that person |
| `POST /api/prayer-requests/{id}/voice-prayer` | Records that the user prayed, and sends that person a voice recording. The body is the file, as `audio/ogg` or `audio/mp4`, up to 4 MB |
| `PUT /api/prayer-requests/{id}/follow` | Follows someone's request |
| `DELETE /api/prayer-requests/{id}/follow` | Unfollows it. Also works if the user can no longer see it |
| `POST /api/prayer-requests/{id}/updates` | Adds an update to one of the user's own requests, from a `text` of 1 to 1,000 characters, and sends it to the followers. `key` is a UUID that the page makes up for each update, and a second call with the same one does nothing |
| `DELETE /api/prayer-requests/{id}/updates/{update_id}` | Deletes an update on one of the user's own requests |
| `GET /api/groups` | Lists the groups the user is in |
| `POST /api/groups` | Creates a group from a `name` of 1 to 50 characters |
| `GET /api/groups/{id}` | Shows a group and its members |
| `GET /api/groups/{id}/prayer-requests` | Lists the 100 newest requests shared with the group |
| `POST /api/groups/{id}/members` | Adds the person with this `username` |
| `PATCH /api/groups/{id}/members/{member_id}` | Sets `can_manage`, which lets a member add and remove people. Owner only |
| `DELETE /api/groups/{id}/members/{member_id}` | Removes someone else |
| `DELETE /api/groups/{id}/members/me` | Leaves a group |
| `PUT /api/groups/{id}/owner` | Makes the member with this `member_id` the owner. Owner only |

Adding and replacing a request need these fields:

```json
{ "text": "For my exams", "visibility": "public", "anonymous": true }
```

`text` is 1 to 1,000 characters, and `visibility` is `only_me`, `groups` or
`public`. With `groups`, also send `group_ids`, a list of at least one group that the user
is in. Every call
needs the header `Authorization: tma <initData>`, where `initData` is the signed text
that Telegram gives the page.

`description` is optional, up to 3,000 characters. If a `PUT` leaves it out, the saved one
stays.

| Error | Meaning |
| --- | --- |
| 401 | The sign-in is missing, wrong or too old |
| 403 | The user is in this group, but may not make this change |
| 404 | The request, group or person doesn't exist, or the user may not do this to it |
| 409 | The user has already prayed for this request, or tried to remove themselves instead of leaving |
| 413, 415 | The recording is too big, or not a kind that Telegram plays |
| 422 | The input is not valid |
| 429 | The user has reached a [limit](#limits) |
| 502 | Telegram refused, so the prayer was not counted |
| 503 | The server has no `TELEGRAM_BOT_TOKEN` |
| 504 | Telegram gave no clear answer, so the prayer was counted but may not have arrived |

While the server runs, http://localhost:8000/docs lists the routes and fields. You
can't try them out there, because it has no Telegram sign-in.

### Limits

These stop one person from flooding the bot. Each person has a limit on new
requests in 24 hours, on requests shared with everyone at a time, on updates in 24 hours,
and on written and voice prayers in 24 hours. The numbers are at the top of `limits.py`. The messages leave them out
on purpose.

The counts come from the saved requests and prayers, so deleting a request makes room for
another. Deleting only an update doesn't, because it was already sent. Prayers that Telegram refused don't count. A plain "I prayed" has no limit,
because it works once for each request and never sends more than one message an hour.

## Database

`requests` holds the prayer requests:

| Column | What it holds |
| --- | --- |
| `id` | The request's number. The newest has the highest |
| `user_id` | The requester's Telegram user ID. The API never sends it to anyone |
| `user_name` | Their Telegram first name when they last saved the request |
| `text` | The request |
| `description` | Longer details, shown when the request is opened. Empty if there are none |
| `visibility` | `only_me`, `groups` or `public` |
| `anonymous` | Whether to hide the name from other users. The name is still stored |
| `created_at` | When the request was added. Editing doesn't change it |

`prayers` has one row for each person who prayed for a request. Deleting the request
deletes them too:

| Column | What it holds |
| --- | --- |
| `request_id` | The request |
| `user_id` | The Telegram user ID of the person who prayed. The API never sends it to anyone |
| `notified_at` | When the bot told the requester about this prayer, or empty if it hasn't yet. At most once an hour for each request, it counts all the empty ones in one message |
| `personal` | Whether it was a written or voice prayer. Its content is not saved |
| `created_at` | When they prayed |

The prayer is saved before the message is sent, so it counts even if Telegram refuses the
message, for example because the requester blocked the bot. Messages are not
retried, and the next one doesn't count those prayers again. Written and voice prayers
work the other way round: they are not saved if Telegram refuses them, so that the sender
can try again. If Telegram gives no clear answer in time, they are saved, so that nothing
is sent twice.

### Follows and updates

| Table | What it holds |
| --- | --- |
| `follows` | Who follows which request, by Telegram user ID. The API never sends these to anyone |
| `request_updates` | The updates on each request. Deleting one empties its `text` and keeps the row, so that it still counts towards the limit |

Deleting a request deletes both. A follow stays when its request is hidden from that person,
so who can see the request is checked again each time an update is read, and before every 8 messages
while one is being sent. An update is saved first, and messages are not retried. One update
stays below Telegram's limit of about 30 messages a second, and the requester waits until all
are sent. If two big ones go out at once, Telegram may refuse some messages. Lists show the
20 newest updates of each request.

### Voice prayers

Telegram plays only a few kinds of file as voice messages, and browsers record others. So
the page repackages each recording first, as
[its guide](../../frontend/prayer-bot/README.md#recording) explains. The server checks how
the file starts, and passes it on in one call without storing it.

Four tables make the groups work:

| Table | What it holds |
| --- | --- |
| `users` | The Telegram user ID, first name and username of everyone who has opened the app, and when they last did, so that they can be added to a group |
| `prayer_groups` | Each group's name and the owner's Telegram user ID |
| `group_members` | Who is in each group, including its owner, with their first name when they were added, and whether the owner lets them add and remove people |
| `request_groups` | Which groups each request is shared with |

The owner can always add and remove people. When the owner leaves, the member with the
lowest `id` becomes the owner, and a group with nobody left is deleted. When someone goes,
their requests are no longer shared with it. A
`groups` request that has no groups left is visible only to the person who wrote it.

## How sign-in works

Telegram signs the user's details with the bot token. `telegram_auth.py` checks that
signature on every request and refuses sign-ins older than 24 hours, so there are no
passwords and nobody can pretend to be another user.

"Only me" and "Hide my name" apply to other users. Whoever runs the bot can still read
everything in the database.
