"""Following someone's request, and the updates that its requester posts.

Updates go to the followers through the bot, without the requester's name. Only
followers who can still see the request get them.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, StringConstraints

from database import open_db
from groups import DatabaseId
from limits import check_updates, lock_user
from prayers import lock_request, quote, visible_to
from telegram_auth import User
from telegram_notify import SENDERS, notify_followers

router = APIRouter(prefix="/api/prayer-requests/{request_id}")


class UpdateInput(BaseModel):
    # With the words around it, it must fit in one Telegram message of 4,096 characters.
    text: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=1000, pattern=r"^[^\x00]*$"
        ),
    ]
    # Made up by the page for each new update, so that trying again can't post it twice.
    key: UUID


@router.put("/follow", status_code=204)
def follow(request_id: DatabaseId, user: User) -> None:
    with open_db() as db:
        lock_request(db, request_id, user.id)
        db.execute(
            "INSERT INTO follows (request_id, user_id) VALUES (%s, %s)"
            " ON CONFLICT DO NOTHING",
            (request_id, user.id),
        )


@router.delete("/follow", status_code=204)
def unfollow(request_id: DatabaseId, user: User) -> None:
    """Always works, also for a request that the user can no longer see."""
    with open_db() as db:
        db.execute(
            "DELETE FROM follows WHERE request_id = %s AND user_id = %s",
            (request_id, user.id),
        )


@router.post("/updates", status_code=204)
def post_update(request_id: DatabaseId, new: UpdateInput, user: User) -> None:
    """Add an update to the user's own request, and send it to the followers."""
    with open_db() as db:
        lock_user(db, user.id)
        if not db.execute(
            "SELECT 1 FROM requests WHERE id = %s AND user_id = %s FOR KEY SHARE",
            (request_id, user.id),
        ).fetchone():
            raise HTTPException(404, "This prayer request no longer exists.")
        added = db.execute(
            "INSERT INTO request_updates (request_id, key, text) VALUES (%s, %s, %s)"
            " ON CONFLICT DO NOTHING RETURNING id",
            (request_id, new.key, new.text),
        ).fetchone()
        if added is None:
            return  # The page lost the first answer and tried again.
        check_updates(db, user.id)
    # Outside the block, so the update is saved even if Telegram is slow or fails.
    send_update(added["id"])


def send_update(update_id: int) -> None:
    """Send an update to the followers, a few at a time.

    Sending to many people takes a while. So each time it checks again who still follows
    the request and can see it, and that the update hasn't been deleted.
    """
    last = 0
    while True:
        with open_db() as db:
            followers = db.execute(
                "SELECT follows.user_id, requests.text AS request, u.text"
                " FROM request_updates AS u"
                " JOIN requests ON requests.id = u.request_id"
                " JOIN follows ON follows.request_id = requests.id"
                " WHERE u.id = %s AND u.text <> '' AND follows.user_id > %s"
                f" AND {visible_to('follows.user_id')}"
                " ORDER BY follows.user_id LIMIT %s",
                (update_id, last, SENDERS),
            ).fetchall()
        if not followers:
            return
        first = followers[0]
        notify_followers(
            [row["user_id"] for row in followers],
            "There is an update on a prayer request you follow.\n\n"
            f"The request: {quote(first['request'])}\n\nThe update:\n{first['text']}",
        )
        last = followers[-1]["user_id"]


@router.delete("/updates/{update_id}", status_code=204)
def delete_update(request_id: DatabaseId, update_id: DatabaseId, user: User) -> None:
    """Erase the words of an update, which also hides it.

    The empty row stays, so that deleting doesn't make room for more messages in a day.
    """
    with open_db() as db:
        deleted = db.execute(
            "UPDATE request_updates SET text = '' WHERE id = %s AND text <> ''"
            " AND request_id IN (SELECT id FROM requests WHERE id = %s AND user_id = %s)",
            (update_id, request_id, user.id),
        )
        if deleted.rowcount == 0:
            raise HTTPException(404, "This update no longer exists.")
