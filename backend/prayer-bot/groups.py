"""Prayer groups, made inside the bot. Only a group's members see what is shared with it."""

from typing import Annotated

from fastapi import APIRouter, HTTPException
from fastapi import Path as PathParam
from psycopg import Connection
from pydantic import BaseModel, Field, StringConstraints

from database import MAX_DATABASE_INTEGER, open_db
from telegram_auth import User

# Joining "me" makes sure that only members can see anything about a group.
SELECT_GROUPS = """
SELECT g.id, g.name, g.owner_id = %(viewer)s AS mine,
       me.can_manage OR g.owner_id = %(viewer)s AS can_manage,
       (SELECT count(*) FROM group_members WHERE group_id = g.id) AS member_count
FROM prayer_groups AS g
JOIN group_members AS me ON me.group_id = g.id AND me.user_id = %(viewer)s
"""

router = APIRouter(prefix="/api/groups")

DatabaseId = Annotated[int, PathParam(ge=1, le=MAX_DATABASE_INTEGER)]


class GroupInput(BaseModel):
    name: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=50, pattern=r"^[^\x00]*$"
        ),
    ]


class NewMember(BaseModel):
    username: Annotated[
        str, StringConstraints(strip_whitespace=True, max_length=50, pattern=r"^[^\x00]*$")
    ]


class MemberChange(BaseModel):
    can_manage: bool


class NewOwner(BaseModel):
    member_id: Annotated[int, Field(ge=1, le=MAX_DATABASE_INTEGER)]


class Group(BaseModel):
    id: int
    name: str
    mine: bool
    # Whether the viewer may add and remove people.
    can_manage: bool
    member_count: int


class Member(BaseModel):
    """The id is the membership's own number, never the Telegram user id."""

    id: int
    name: str
    owner: bool
    can_manage: bool
    me: bool


class GroupDetails(Group):
    # The earliest member comes first.
    members: list[Member]


def save_user(db: Connection, user: User) -> None:
    """Remember the user's name and username, so that others can add them to a group.

    Telegram lets people give up a username, and someone else can then take it. A page
    that was opened before that still sends the old one, so the newest sign-in counts.
    """
    saved = db.execute(
        "SELECT signed_in_at FROM users WHERE user_id = %s", (user.id,)
    ).fetchone()
    if saved and saved["signed_in_at"] >= user.signed_in_at:
        return
    # One at a time, because two people may be swapping usernames.
    db.execute("SELECT pg_advisory_xact_lock(2)")
    username = user.username
    if username:
        db.execute(
            "UPDATE users SET username = NULL WHERE lower(username) = lower(%s)"
            " AND user_id <> %s AND signed_in_at <= %s",
            (username, user.id, user.signed_in_at),
        )
        if db.execute(
            "SELECT 1 FROM users WHERE lower(username) = lower(%s) AND user_id <> %s",
            (username, user.id),
        ).fetchone():
            username = None  # Someone has taken it since.
    db.execute(
        "INSERT INTO users (user_id, name, username, signed_in_at)"
        " VALUES (%s, %s, %s, %s) ON CONFLICT (user_id) DO UPDATE SET"
        " name = excluded.name, username = excluded.username,"
        " signed_in_at = excluded.signed_in_at"
        " WHERE users.signed_in_at < excluded.signed_in_at",
        (user.id, user.name, username, user.signed_in_at),
    )


def find_group(db: Connection, group_id: int, user_id: int) -> dict:
    """Return the group if the user is a member. Others can't tell that it exists."""
    group = db.execute(
        SELECT_GROUPS + "WHERE g.id = %(id)s", {"viewer": user_id, "id": group_id}
    ).fetchone()
    if group is None:
        raise HTTPException(404, "This group no longer exists, or you are not in it.")
    return group


def lock_group(db: Connection, group_id: int, user_id: int) -> dict:
    """Return the group like find_group, and make other changes to it wait their turn.

    Every change to a group's people starts with this, so the rights that are checked
    can't change halfway, and two changes can't block each other.
    """
    db.execute("SELECT FROM prayer_groups WHERE id = %s FOR UPDATE", (group_id,))
    return find_group(db, group_id, user_id)


def find_member(db: Connection, group_id: int, member_id: int) -> dict:
    member = db.execute(
        "SELECT user_id, can_manage FROM group_members WHERE id = %s AND group_id = %s",
        (member_id, group_id),
    ).fetchone()
    if member is None:
        raise HTTPException(404, "This person is no longer in the group.")
    return member


def remove_member(db: Connection, group_id: int, user_id: int) -> None:
    """Remove a member, and stop sharing their requests with the group."""
    db.execute(
        "DELETE FROM group_members WHERE group_id = %s AND user_id = %s",
        (group_id, user_id),
    )
    db.execute(
        "DELETE FROM request_groups WHERE group_id = %s"
        " AND request_id IN (SELECT id FROM requests WHERE user_id = %s)",
        (group_id, user_id),
    )


def share_with_groups(
    db: Connection, request_id: int, group_ids: set[int], user_id: int
) -> None:
    """Make these the only groups that a request is shared with."""
    # The lock makes this wait if someone is being removed from one of them right now.
    db.execute(
        "SELECT FROM prayer_groups WHERE id = ANY(%s) ORDER BY id FOR KEY SHARE",
        (list(group_ids),),
    )
    db.execute("DELETE FROM request_groups WHERE request_id = %s", (request_id,))
    shared = db.execute(
        "INSERT INTO request_groups (request_id, group_id)"
        " SELECT %s, group_id FROM group_members"
        " WHERE user_id = %s AND group_id = ANY(%s)",
        (request_id, user_id, list(group_ids)),
    )
    if shared.rowcount != len(group_ids):
        raise HTTPException(404, "You are no longer in one of these groups.")


@router.get("")
def list_groups(user: User) -> list[Group]:
    """The groups the user is in, by name."""
    with open_db() as db:
        rows = db.execute(
            SELECT_GROUPS + "ORDER BY lower(g.name), g.id", {"viewer": user.id}
        ).fetchall()
    return [Group(**row) for row in rows]


@router.post("", status_code=201)
def create_group(new: GroupInput, user: User) -> Group:
    with open_db() as db:
        added = db.execute(
            "INSERT INTO prayer_groups (name, owner_id) VALUES (%s, %s) RETURNING id",
            (new.name, user.id),
        ).fetchone()
        db.execute(
            "INSERT INTO group_members (group_id, user_id, user_name, can_manage)"
            " VALUES (%s, %s, %s, false)",
            (added["id"], user.id, user.name),
        )
        return Group(**find_group(db, added["id"], user.id))


@router.get("/{group_id}")
def show_group(group_id: DatabaseId, user: User) -> GroupDetails:
    with open_db() as db:
        group = find_group(db, group_id, user.id)
        members = db.execute(
            "SELECT m.id, m.user_name AS name, m.user_id = g.owner_id AS owner,"
            " m.can_manage OR m.user_id = g.owner_id AS can_manage, m.user_id = %s AS me"
            " FROM group_members AS m JOIN prayer_groups AS g ON g.id = m.group_id"
            " WHERE g.id = %s ORDER BY m.id",
            (user.id, group_id),
        ).fetchall()
    return GroupDetails(**group, members=members)


@router.post("/{group_id}/members", status_code=204)
def add_to_group(group_id: DatabaseId, new: NewMember, user: User) -> None:
    """Add someone who has opened the app, by their Telegram username."""
    username = new.username.removeprefix("@")
    with open_db() as db:
        if not lock_group(db, group_id, user.id)["can_manage"]:
            raise HTTPException(403, "You can't add people to this group.")
        added = db.execute(
            "INSERT INTO group_members (group_id, user_id, user_name, can_manage)"
            " SELECT %s, user_id, name, false FROM users WHERE lower(username) = lower(%s)"
            # Changes nothing for someone who is in the group already.
            " ON CONFLICT (group_id, user_id) DO UPDATE SET user_name = excluded.user_name",
            (group_id, username),
        )
        if added.rowcount == 0:
            raise HTTPException(
                404,
                f"@{username} was not found. Check the username, and ask them to open"
                " this bot once.",
            )


@router.patch("/{group_id}/members/{member_id}", status_code=204)
def change_member(
    group_id: DatabaseId, member_id: DatabaseId, change: MemberChange, user: User
) -> None:
    """The owner decides who else may add and remove people."""
    with open_db() as db:
        if not lock_group(db, group_id, user.id)["mine"]:
            raise HTTPException(403, "Only the owner can do this.")
        find_member(db, group_id, member_id)
        db.execute(
            # Not for the owner, whose rights come from owning the group.
            "UPDATE group_members SET can_manage = %s WHERE id = %s AND user_id <> %s",
            (change.can_manage, member_id, user.id),
        )


@router.put("/{group_id}/owner", status_code=204)
def pass_ownership(group_id: DatabaseId, new: NewOwner, user: User) -> None:
    """Make another member the owner. The old owner becomes an ordinary member."""
    with open_db() as db:
        if not lock_group(db, group_id, user.id)["mine"]:
            raise HTTPException(403, "Only the owner can do this.")
        set_owner(db, group_id, find_member(db, group_id, new.member_id)["user_id"])


def set_owner(db: Connection, group_id: int, user_id: int) -> None:
    db.execute(
        "UPDATE prayer_groups SET owner_id = %s WHERE id = %s", (user_id, group_id)
    )
    # The owner's rights come from owning the group, and must end with it.
    db.execute(
        "UPDATE group_members SET can_manage = false WHERE group_id = %s AND user_id = %s",
        (group_id, user_id),
    )


@router.delete("/{group_id}/members/me", status_code=204)
def leave_group(group_id: DatabaseId, user: User) -> None:
    """Leave. The earliest member takes over from an owner, and an empty group goes."""
    with open_db() as db:
        group = lock_group(db, group_id, user.id)
        remove_member(db, group_id, user.id)
        earliest = db.execute(
            "SELECT user_id FROM group_members WHERE group_id = %s ORDER BY id LIMIT 1",
            (group_id,),
        ).fetchone()
        if earliest is None:
            db.execute("DELETE FROM prayer_groups WHERE id = %s", (group_id,))
        elif group["mine"]:
            set_owner(db, group_id, earliest["user_id"])


@router.delete("/{group_id}/members/{member_id}", status_code=204)
def remove_from_group(group_id: DatabaseId, member_id: DatabaseId, user: User) -> None:
    """Remove someone else. Only the owner can remove people who may do this too."""
    with open_db() as db:
        group = lock_group(db, group_id, user.id)
        member = find_member(db, group_id, member_id)
        if member["user_id"] == user.id:
            raise HTTPException(409, "To remove yourself, leave the group.")
        owner = find_group(db, group_id, member["user_id"])["mine"]
        if not group["mine"] and (not group["can_manage"] or member["can_manage"] or owner):
            raise HTTPException(403, "You can't remove this person.")
        remove_member(db, group_id, member["user_id"])
