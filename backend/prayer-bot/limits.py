"""Limits that stop one person from flooding the lists, or other people's chats."""

from fastapi import HTTPException
from psycopg import Connection

MAX_NEW_REQUESTS_A_DAY = 20
# The Everyone tab lists 100, so nobody can push everyone else's requests off it.
MAX_PUBLIC_REQUESTS = 10
# Written and voice prayers together. "I prayed" has no limit, because one person can
# only tap it once for each request, and its messages are at most one an hour.
MAX_PERSONAL_PRAYERS_A_DAY = 20
# On all of a person's requests together. Each one is a message to every follower.
MAX_UPDATES_A_DAY = 10

# Shown to users. They leave out the numbers on purpose.
TOO_MANY_REQUESTS = "You have reached the limit for new requests. Please try again later."
TOO_MANY_PUBLIC = (
    "You have reached the limit for requests shared with everyone. To share this one,"
    " delete an older one first."
)
TOO_MANY_PRAYERS = (
    "You have reached the limit for written and voice prayers. Please try again later."
)
TOO_MANY_UPDATES = "You have reached the limit for updates. Please try again later."


def lock_user(db: Connection, user_id: int) -> None:
    """Make this person's calls take turns, so that many at once can't pass a limit.

    Call it before locking anything else, or two calls could block each other.
    """
    # Negative, because positive numbers are used for other locks. Telegram's are positive.
    db.execute("SELECT pg_advisory_xact_lock(%s)", (-user_id,))


def check_new_requests(db: Connection, user_id: int) -> None:
    """Refuse another new request, whoever can see it. Needs lock_user first."""
    added = db.execute(
        "SELECT count(*) AS n FROM requests"
        " WHERE user_id = %s AND created_at > now() - interval '1 day'",
        (user_id,),
    ).fetchone()["n"]
    if added >= MAX_NEW_REQUESTS_A_DAY:
        raise HTTPException(429, TOO_MANY_REQUESTS)


def check_public_requests(
    db: Connection, user_id: int, request_id: int | None = None
) -> None:
    """Refuse to share one more request with everyone. Needs lock_user first.

    With a request_id, that request is being edited. If everyone can see it already, it
    can always be edited, even by someone who shared more before this limit existed.
    """
    shared = db.execute(
        "SELECT count(*) AS n, coalesce(bool_or(id = %s), false) AS already"
        " FROM requests WHERE user_id = %s AND visibility = 'public'",
        (request_id, user_id),
    ).fetchone()
    if shared["n"] >= MAX_PUBLIC_REQUESTS and not shared["already"]:
        raise HTTPException(429, TOO_MANY_PUBLIC)


def check_personal_prayers(db: Connection, user_id: int) -> None:
    """Refuse a written or voice prayer that was just added, if it is one too many.

    Needs lock_user first. The message has to stay about all requests together. A limit
    for each person would reveal that two anonymous requests are from the same one.
    """
    sent = db.execute(
        "SELECT count(*) AS n FROM prayers"
        " WHERE user_id = %s AND personal AND created_at > now() - interval '1 day'",
        (user_id,),
    ).fetchone()["n"]
    if sent > MAX_PERSONAL_PRAYERS_A_DAY:
        raise HTTPException(429, TOO_MANY_PRAYERS)


def check_updates(db: Connection, user_id: int) -> None:
    """Refuse an update that was just added, if it is one too many. Needs lock_user first."""
    posted = db.execute(
        "SELECT count(*) AS n FROM request_updates AS u"
        " JOIN requests AS r ON r.id = u.request_id"
        " WHERE r.user_id = %s AND u.created_at > now() - interval '1 day'",
        (user_id,),
    ).fetchone()["n"]
    if posted > MAX_UPDATES_A_DAY:
        raise HTTPException(429, TOO_MANY_UPDATES)
