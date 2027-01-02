"""Praying for someone's request: a tap, written words, or a voice recording.

Written and voice prayers go to the requester through the bot, without the sender's
name. They are never saved here.
"""

from typing import Annotated

from fastapi import APIRouter, Body, Header, HTTPException
from psycopg import Connection
from pydantic import BaseModel, StringConstraints

from database import open_db
from groups import DatabaseId
from limits import check_personal_prayers, lock_user
from telegram_auth import User
from telegram_notify import File, call_telegram, notify_requester


def visible_to(person: str) -> str:
    """SQL for whether someone may see another person's request.

    The person is a column or placeholder in the query, never text from a user.
    """
    return f"""
(visibility = 'public' OR visibility = 'groups' AND EXISTS (
    SELECT FROM request_groups AS r JOIN group_members AS m ON m.group_id = r.group_id
    WHERE r.request_id = requests.id AND m.user_id = {person}))
"""


VISIBLE_TO_VIEWER = visible_to("%(viewer)s")

ALREADY_PRAYED = "You have already prayed for this request. Nothing more was sent."
NOT_DELIVERED = (
    "Your prayer could not be delivered. Please try again, or tap I prayed instead."
)
MAYBE_DELIVERED = (
    "Telegram is slow, so we can't tell whether your prayer arrived. It was counted, and"
    " you don't need to send it again."
)

# The file name, and the bytes that every such file has at a certain place. The page
# turns each recording into one of these, because Telegram plays no others as voice.
VOICE_FORMATS = {
    "audio/ogg": ("prayer.ogg", 0, b"OggS"),
    "audio/mp4": ("prayer.m4a", 4, b"ftyp"),
}
# Vercel refuses anything over 4.5 MB. The page stops recording after 3 minutes, which is
# well below this.
MAX_RECORDING_BYTES = 4_000_000

router = APIRouter()


class PrayerInput(BaseModel):
    # With the words around it, it must fit in one Telegram message of 4,096 characters.
    text: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=2000),
    ]


@router.post("/api/prayer-requests/{request_id}/prayers", status_code=204)
def pray(request_id: DatabaseId, user: User, prayer: PrayerInput | None = None) -> None:
    """Record that the user prayed, and send the words they wrote, if any."""
    if prayer:
        send_personal_prayer(request_id, user.id, words=prayer.text)
    else:
        record_prayer(request_id, user.id)


@router.post("/api/prayer-requests/{request_id}/voice-prayer", status_code=204)
def pray_aloud(
    request_id: DatabaseId,
    user: User,
    recording: Annotated[bytes, Body(media_type="audio/ogg")],
    content_type: Annotated[str, Header()] = "",
) -> None:
    """Send a voice recording, which is the whole body of the call."""
    name, start, marker = VOICE_FORMATS.get(content_type, ("", 0, b"-"))
    if not name or not recording.startswith(marker, start):
        raise HTTPException(415, "This recording can't be sent. Please try again.")
    if len(recording) > MAX_RECORDING_BYTES:
        raise HTTPException(413, "This recording is too long to send.")
    send_personal_prayer(request_id, user.id, voice=(name, content_type, recording))


def record_prayer(request_id: int, user_id: int) -> None:
    """Save a prayer without words, and tell the requester at most once an hour."""
    with open_db() as db:
        request = lock_request(db, request_id, user_id)
        added = db.execute(
            "INSERT INTO prayers (request_id, user_id) VALUES (%s, %s)"
            " ON CONFLICT DO NOTHING",
            (request_id, user_id),
        )
        if added.rowcount == 0:
            return
        # Personal prayers have messages of their own, which don't delay this one.
        told = db.execute(
            "SELECT count(notified_at) > 0 AS before,"
            " coalesce(max(notified_at) FILTER (WHERE NOT personal)"
            " > now() - interval '1 hour', false) AS recently"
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


def send_personal_prayer(
    request_id: int, user_id: int, words: str = "", voice: File | None = None
) -> None:
    """Send a written or voice prayer, and save that the user prayed.

    Unlike a tap, it doesn't count if Telegram refused it, so that the user can try
    again. If Telegram never answered, it counts, so that it can't be sent twice.
    """
    with open_db() as db:
        lock_user(db, user_id)
        request = lock_request(db, request_id, user_id)
        added = db.execute(
            "INSERT INTO prayers (request_id, user_id, personal, notified_at)"
            " VALUES (%s, %s, true, now()) ON CONFLICT DO NOTHING",
            (request_id, user_id),
        )
        if added.rowcount == 0:
            raise HTTPException(409, ALREADY_PRAYED)
        check_personal_prayers(db, user_id)
        your_request = f"Your request: {quote(request['text'])}"
        # Inside the block, so that an error here also undoes the saved prayer.
        if voice:
            delivered = call_telegram(
                "sendVoice",
                {"voice": voice},
                chat_id=request["user_id"],
                caption=f"Someone recorded a prayer for you!\n\n{your_request}",
            )
        else:
            delivered = call_telegram(
                "sendMessage",
                chat_id=request["user_id"],
                text=f"Someone wrote a prayer for you!\n\n{your_request}"
                f"\n\nTheir words:\n{words}",
                link_preview_options={"is_disabled": True},
            )
        if delivered is False:
            raise HTTPException(502, NOT_DELIVERED)
    if delivered is None:
        raise HTTPException(504, MAYBE_DELIVERED)


def lock_request(db: Connection, request_id: int, user_id: int) -> dict:
    """Return someone else's request, if the user may see it.

    The lock makes prayers for one request take turns, so that two at once can't both
    send a message.
    """
    request = db.execute(
        "SELECT user_id, text FROM requests"
        f" WHERE id = %(id)s AND user_id <> %(viewer)s AND {VISIBLE_TO_VIEWER}"
        " FOR UPDATE",
        {"id": request_id, "viewer": user_id},
    ).fetchone()
    if request is None:
        raise HTTPException(404, "This prayer request no longer exists.")
    return request


def quote(text: str) -> str:
    """The request in quotation marks, cut short so that it only reminds."""
    return f"“{text if len(text) <= 200 else text[:199] + '…'}”"
