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

FRONTEND_DIST = Path(__file__).parent / "dist"
MAX_DATABASE_INTEGER = 2**63 - 1
MAX_PUBLIC_REQUESTS = 100

# What a user may know about a request. It never includes the user id, and the name
# is left out when the requester chose to hide it. The first "%s" is the viewer's id.
SELECT_REQUESTS = """
SELECT id, text, created_at, visibility, anonymous, user_id = %s AS mine,
       CASE WHEN anonymous THEN NULL ELSE user_name END AS name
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
    # No defaults, so an edit can never reveal a request or a name by leaving one out.
    visibility: Literal["only_me", "public"]
    anonymous: bool


class PrayerRequest(BaseModel):
    id: int
    text: str
    created_at: datetime
    visibility: Literal["only_me", "public"]
    anonymous: bool
    mine: bool
    name: str | None


@app.get("/api/prayer-requests")
def list_my_requests(user: User) -> list[PrayerRequest]:
    """The signed-in user's own requests, newest first."""
    with open_db() as db:
        rows = db.execute(
            SELECT_REQUESTS + "WHERE user_id = %s ORDER BY id DESC", (user.id, user.id)
        ).fetchall()
    return [PrayerRequest(**row) for row in rows]


@app.get("/api/prayer-requests/public")
def list_public_requests(user: User) -> list[PrayerRequest]:
    """The newest requests that are visible to everyone using the bot."""
    with open_db() as db:
        rows = db.execute(
            SELECT_REQUESTS + "WHERE visibility = 'public' ORDER BY id DESC LIMIT %s",
            (user.id, MAX_PUBLIC_REQUESTS),
        ).fetchall()
    return [PrayerRequest(**row) for row in rows]


@app.post("/api/prayer-requests", status_code=201)
def add_request(new: PrayerRequestInput, user: User) -> PrayerRequest:
    with open_db() as db:
        added = db.execute(
            "INSERT INTO requests (user_id, user_name, text, visibility, anonymous)"
            " VALUES (%s, %s, %s, %s, %s) RETURNING id",
            (user.id, user.name, new.text, new.visibility, new.anonymous),
        ).fetchone()
        row = db.execute(
            SELECT_REQUESTS + "WHERE id = %s", (user.id, added["id"])
        ).fetchone()
    return PrayerRequest(**row)


@app.put("/api/prayer-requests/{request_id}")
def edit_request(
    request_id: RequestId, new: PrayerRequestInput, user: User
) -> PrayerRequest:
    with open_db() as db:
        edited = db.execute(
            "UPDATE requests SET user_name = %s, text = %s, visibility = %s,"
            " anonymous = %s WHERE id = %s AND user_id = %s",
            (user.name, new.text, new.visibility, new.anonymous, request_id, user.id),
        )
        if edited.rowcount == 0:
            raise HTTPException(404, "Prayer request not found.")
        row = db.execute(
            SELECT_REQUESTS + "WHERE id = %s", (user.id, request_id)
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
