"""Prayer bot API, which also serves the built Mini App page."""

from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, StringConstraints

from database import open_db
from telegram_auth import current_user_id

FRONTEND_DIST = Path(__file__).parents[2] / "frontend" / "prayer-bot" / "dist"

app = FastAPI(title="Prayer bot")

UserId = Annotated[int, Depends(current_user_id)]


class NewPrayerRequest(BaseModel):
    text: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)
    ]


class PrayerRequest(BaseModel):
    id: int
    text: str
    created_at: str


@app.get("/api/prayer-requests")
def list_prayer_requests(user_id: UserId) -> list[PrayerRequest]:
    """The signed-in user's own requests, newest first."""
    with open_db() as db:
        rows = db.execute(
            "SELECT id, text, created_at FROM prayer_requests WHERE user_id = ?"
            " ORDER BY id DESC",
            (user_id,),
        ).fetchall()
    return [PrayerRequest(**row) for row in rows]


@app.post("/api/prayer-requests", status_code=201)
def add_prayer_request(new_request: NewPrayerRequest, user_id: UserId) -> PrayerRequest:
    with open_db() as db:
        row = db.execute(
            "INSERT INTO prayer_requests (user_id, text) VALUES (?, ?)"
            " RETURNING id, text, created_at",
            (user_id, new_request.text),
        ).fetchone()
    return PrayerRequest(**row)


# Must come last, because it answers every path that no route above matches.
if FRONTEND_DIST.is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True))
