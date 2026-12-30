"""Prayer bot API, which also serves the built Mini App page."""

import hmac
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi import Path as PathParam
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, StringConstraints
from vercel.headers import set_headers

from backup import save_backup
from database import create_tables, open_db
from telegram_auth import TelegramUser, current_user
from telegram_notify import notify_requester

FRONTEND_DIST = Path(__file__).parent / "dist"
MAX_DATABASE_INTEGER = 2**63 - 1
MAX_PUBLIC_REQUESTS = 100

# What a user may know about a request. It never includes the user id, and the name
# is left out when the requester chose to hide it. Only the requester gets the count.
SELECT_REQUESTS = """
SELECT id, text, description, created_at, visibility, anonymous, user_id = %(viewer)s AS mine,
       CASE WHEN anonymous THEN NULL ELSE user_name END AS name,
       EXISTS (SELECT FROM prayers
               WHERE request_id = requests.id AND user_id = %(viewer)s) AS prayed,
       CASE WHEN user_id = %(viewer)s THEN
           (SELECT count(*) FROM prayers WHERE request_id = requests.id)
       END AS prayer_count
FROM requests
"""


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Runs once when the server starts."""
    create_tables()
    yield


app = FastAPI(title="Prayer bot", lifespan=lifespan)

User = Annotated[TelegramUser, Depends(current_user)]
RequestId = Annotated[int, PathParam(ge=1, le=MAX_DATABASE_INTEGER)]


class PrayerRequestInput(BaseModel):
    text: Annotated[
        str,
        # Postgres can't store the zero character, so the pattern refuses it.
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=1000, pattern=r"^[^\x00]*$"
        ),
    ]
    # None, or left out, keeps the description that is already saved.
    description: (
        Annotated[
            str,
            StringConstraints(
                strip_whitespace=True, max_length=3000, pattern=r"^[^\x00]*$"
            ),
        ]
        | None
    ) = None
    # No defaults, so an edit can never reveal a request or a name by leaving one out.
    visibility: Literal["only_me", "public"]
    anonymous: bool


class PrayerRequest(BaseModel):
    id: int
    text: str
    description: str
    created_at: datetime
    visibility: Literal["only_me", "public"]
    anonymous: bool
    mine: bool
    name: str | None
    prayed: bool
    prayer_count: int | None


@app.get("/api/prayer-requests")
def list_my_requests(user: User) -> list[PrayerRequest]:
    """The signed-in user's own requests, newest first."""
    with open_db() as db:
        rows = db.execute(
            SELECT_REQUESTS + "WHERE user_id = %(viewer)s ORDER BY id DESC", {"viewer": user.id}
        ).fetchall()
    return [PrayerRequest(**row) for row in rows]


@app.get("/api/prayer-requests/public")
def list_public_requests(user: User) -> list[PrayerRequest]:
    """The newest requests that are visible to everyone using the bot."""
    with open_db() as db:
        rows = db.execute(
            SELECT_REQUESTS + "WHERE visibility = 'public' ORDER BY id DESC LIMIT %(limit)s",
            {"viewer": user.id, "limit": MAX_PUBLIC_REQUESTS},
        ).fetchall()
    return [PrayerRequest(**row) for row in rows]


@app.post("/api/prayer-requests", status_code=201)
def add_request(new: PrayerRequestInput, user: User) -> PrayerRequest:
    with open_db() as db:
        added = db.execute(
            "INSERT INTO requests (user_id, user_name, text, description, visibility,"
            " anonymous) VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
            (
                user.id,
                user.name,
                new.text,
                new.description or "",
                new.visibility,
                new.anonymous,
            ),
        ).fetchone()
        row = db.execute(
            SELECT_REQUESTS + "WHERE id = %(id)s", {"viewer": user.id, "id": added["id"]}
        ).fetchone()
    return PrayerRequest(**row)


@app.put("/api/prayer-requests/{request_id}")
def edit_request(
    request_id: RequestId, new: PrayerRequestInput, user: User
) -> PrayerRequest:
    with open_db() as db:
        edited = db.execute(
            "UPDATE requests SET user_name = %s, text = %s,"
            " description = coalesce(%s, description), visibility = %s,"
            " anonymous = %s WHERE id = %s AND user_id = %s",
            (
                user.name,
                new.text,
                new.description,
                new.visibility,
                new.anonymous,
                request_id,
                user.id,
            ),
        )
        if edited.rowcount == 0:
            raise HTTPException(404, "Prayer request not found.")
        row = db.execute(
            SELECT_REQUESTS + "WHERE id = %(id)s", {"viewer": user.id, "id": request_id}
        ).fetchone()
    return PrayerRequest(**row)


@app.delete("/api/prayer-requests/{request_id}", status_code=204)
def delete_request(request_id: RequestId, user: User) -> None:
    with open_db() as db:
        deleted = db.execute(
            "DELETE FROM requests WHERE id = %s AND user_id = %s",
            (request_id, user.id),
        )
        if deleted.rowcount == 0:
            raise HTTPException(404, "Prayer request not found.")


@app.post("/api/prayer-requests/{request_id}/prayers", status_code=204)
def pray(request_id: RequestId, user: User) -> None:
    """Record that the user prayed, and tell the requester at most once an hour."""
    with open_db() as db:
        # The lock makes prayers for one request take turns, so that two at once
        # can't both send a message.
        request = db.execute(
            "SELECT user_id FROM requests"
            " WHERE id = %s AND visibility = 'public' AND user_id <> %s FOR UPDATE",
            (request_id, user.id),
        ).fetchone()
        if request is None:
            raise HTTPException(404, "Prayer request not found.")
        added = db.execute(
            "INSERT INTO prayers (request_id, user_id) VALUES (%s, %s)"
            " ON CONFLICT DO NOTHING",
            (request_id, user.id),
        )
        if added.rowcount == 0:
            return
        told = db.execute(
            "SELECT count(notified_at) > 0 AS before,"
            " coalesce(max(notified_at) > now() - interval '1 hour', false) AS recently"
            " FROM prayers WHERE request_id = %s",
            (request_id,),
        ).fetchone()
        if told["recently"]:
            return  # The next message will count this prayer too.
        new_prayers = db.execute(
            "UPDATE prayers SET notified_at = now()"
            " WHERE request_id = %s AND notified_at IS NULL",
            (request_id,),
        ).rowcount
    # Outside the block, so the prayer is saved even if Telegram is slow or fails.
    notify_requester(request["user_id"], new_prayers, told["before"])


@app.get("/api/backup", include_in_schema=False)
def run_backup(request: Request, authorization: Annotated[str, Header()] = "") -> None:
    """Vercel calls this every night and sends CRON_SECRET, so that nobody else can."""
    secret = os.environ.get("CRON_SECRET", "")
    expected = f"Bearer {secret}"
    if not secret or not hmac.compare_digest(authorization.encode(), expected.encode()):
        raise HTTPException(401, "Only the backup schedule can do this.")
    # Vercel sends the key to the backup store in a header, and this lets it be found.
    set_headers(request.headers)
    save_backup()


# Must come last, because it answers every path that no route above matches.
if FRONTEND_DIST.is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True))
