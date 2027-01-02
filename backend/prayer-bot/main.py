"""Prayer bot API, which also serves the built Mini App page."""

import hmac
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal, Self

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints, model_validator
from vercel.headers import set_headers

from backup import save_backup
from database import MAX_DATABASE_INTEGER, create_tables, open_db
from follows import router as follows_router
from groups import DatabaseId, find_group, save_user, share_with_groups
from groups import router as groups_router
from limits import check_new_requests, check_public_requests, lock_user
from prayers import VISIBLE_TO_VIEWER
from prayers import router as prayers_router
from telegram_auth import User

FRONTEND_DIST = Path(__file__).parent / "dist"
MAX_LISTED_REQUESTS = 100
MAX_LISTED_UPDATES = 20  # for each request

# What a user may know about a request. It never includes the user id, and the name
# is left out when the requester chose to hide it. Only the requester gets the count and
# the names of the groups.
SELECT_REQUESTS = f"""
SELECT id, text, description, created_at, visibility, anonymous, user_id = %(viewer)s AS mine,
       CASE WHEN anonymous THEN NULL ELSE user_name END AS name,
       EXISTS (SELECT FROM prayers
               WHERE request_id = requests.id AND user_id = %(viewer)s) AS prayed,
       EXISTS (SELECT FROM follows
               WHERE request_id = requests.id AND user_id = %(viewer)s) AS followed,
       ARRAY(SELECT json_build_object('id', u.id, 'text', u.text, 'created_at', u.created_at)
             FROM request_updates AS u
             WHERE u.request_id = requests.id AND u.text <> ''
             ORDER BY u.id DESC LIMIT {MAX_LISTED_UPDATES}) AS updates,
       CASE WHEN user_id = %(viewer)s THEN
           (SELECT count(*) FROM prayers WHERE request_id = requests.id)
       END AS prayer_count,
       ARRAY(SELECT json_build_object('id', g.id, 'name', g.name)
             FROM request_groups AS r JOIN prayer_groups AS g ON g.id = r.group_id
             WHERE r.request_id = requests.id AND requests.user_id = %(viewer)s
             ORDER BY lower(g.name), g.id) AS groups
FROM requests
"""


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Runs once when the server starts."""
    create_tables()
    yield


app = FastAPI(title="Prayer bot", lifespan=lifespan)
app.include_router(groups_router)
app.include_router(prayers_router)
app.include_router(follows_router)

Visibility = Literal["only_me", "groups", "public"]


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
    visibility: Visibility
    anonymous: bool
    # Which groups can see it. Only used when the visibility is "groups".
    group_ids: Annotated[
        set[Annotated[int, Field(ge=1, le=MAX_DATABASE_INTEGER)]], Field(max_length=100)
    ] = set()

    @model_validator(mode="after")
    def check_groups(self) -> Self:
        if self.visibility != "groups":
            self.group_ids = set()
        elif not self.group_ids:
            raise ValueError("Choose at least one group.")
        return self


class RequestGroup(BaseModel):
    id: int
    name: str


class RequestUpdate(BaseModel):
    id: int
    text: str
    created_at: datetime


class PrayerRequest(BaseModel):
    id: int
    text: str
    description: str
    created_at: datetime
    visibility: Visibility
    anonymous: bool
    mine: bool
    name: str | None
    prayed: bool
    followed: bool
    # The newest comes first.
    updates: list[RequestUpdate]
    prayer_count: int | None
    groups: list[RequestGroup]


@app.get("/api/prayer-requests")
def list_my_requests(user: User) -> list[PrayerRequest]:
    """The signed-in user's own requests, newest first. The page opens with this."""
    with open_db() as db:
        save_user(db, user)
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
            {"viewer": user.id, "limit": MAX_LISTED_REQUESTS},
        ).fetchall()
    return [PrayerRequest(**row) for row in rows]


@app.get("/api/prayer-requests/followed")
def list_followed_requests(user: User) -> list[PrayerRequest]:
    """All requests that the user follows and can still see. Any of them can be unfollowed."""
    with open_db() as db:
        rows = db.execute(
            SELECT_REQUESTS
            + "WHERE id IN (SELECT request_id FROM follows WHERE user_id = %(viewer)s)"
            f" AND {VISIBLE_TO_VIEWER} ORDER BY id DESC",
            {"viewer": user.id},
        ).fetchall()
    return [PrayerRequest(**row) for row in rows]


@app.get("/api/groups/{group_id}/prayer-requests")
def list_group_requests(group_id: DatabaseId, user: User) -> list[PrayerRequest]:
    """The newest requests shared with a group that the user is in."""
    with open_db() as db:
        find_group(db, group_id, user.id)
        rows = db.execute(
            SELECT_REQUESTS
            + "WHERE visibility = 'groups' AND id IN"
            " (SELECT request_id FROM request_groups WHERE group_id = %(group)s)"
            " ORDER BY id DESC LIMIT %(limit)s",
            {"viewer": user.id, "group": group_id, "limit": MAX_LISTED_REQUESTS},
        ).fetchall()
    return [PrayerRequest(**row) for row in rows]


@app.post("/api/prayer-requests", status_code=201)
def add_request(new: PrayerRequestInput, user: User) -> PrayerRequest:
    with open_db() as db:
        lock_user(db, user.id)
        check_new_requests(db, user.id)
        if new.visibility == "public":
            check_public_requests(db, user.id)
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
        share_with_groups(db, added["id"], new.group_ids, user.id)
        row = db.execute(
            SELECT_REQUESTS + "WHERE id = %(id)s", {"viewer": user.id, "id": added["id"]}
        ).fetchone()
    return PrayerRequest(**row)


@app.put("/api/prayer-requests/{request_id}")
def edit_request(
    request_id: DatabaseId, new: PrayerRequestInput, user: User
) -> PrayerRequest:
    with open_db() as db:
        lock_user(db, user.id)
        if new.visibility == "public":
            check_public_requests(db, user.id, request_id)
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
            raise HTTPException(404, "This prayer request no longer exists.")
        share_with_groups(db, request_id, new.group_ids, user.id)
        row = db.execute(
            SELECT_REQUESTS + "WHERE id = %(id)s", {"viewer": user.id, "id": request_id}
        ).fetchone()
    return PrayerRequest(**row)


@app.delete("/api/prayer-requests/{request_id}", status_code=204)
def delete_request(request_id: DatabaseId, user: User) -> None:
    with open_db() as db:
        deleted = db.execute(
            "DELETE FROM requests WHERE id = %s AND user_id = %s",
            (request_id, user.id),
        )
        if deleted.rowcount == 0:
            raise HTTPException(404, "This prayer request no longer exists.")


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
