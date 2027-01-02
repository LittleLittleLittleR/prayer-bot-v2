"""Stores prayer requests in a Postgres database."""

import os
from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row

# Every table, for backups. A table that refers to another goes after it.
TABLES = [
    "users",
    "requests",
    "prayers",
    "prayer_groups",
    "group_members",
    "request_groups",
    "follows",
    "request_updates",
]

MAX_DATABASE_INTEGER = 2**63 - 1

# This runs on the live database each time the server starts, so it must never remove
# or empty anything. To change a table that exists, add to NEW_COLUMNS below.
CREATE_TABLES = """
-- Everyone who has opened the app, so that they can be added to a group by username.
CREATE TABLE IF NOT EXISTS users (
    user_id BIGINT PRIMARY KEY,
    name TEXT NOT NULL,
    username TEXT,
    signed_in_at BIGINT NOT NULL -- in Unix seconds
);
CREATE UNIQUE INDEX IF NOT EXISTS users_username ON users (lower(username));

CREATE TABLE IF NOT EXISTS requests (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id BIGINT NOT NULL,
    user_name TEXT NOT NULL,
    text TEXT NOT NULL,
    visibility TEXT NOT NULL,
    anonymous BOOLEAN NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- One row for each person who prayed for a request.
CREATE TABLE IF NOT EXISTS prayers (
    request_id BIGINT NOT NULL REFERENCES requests (id) ON DELETE CASCADE,
    user_id BIGINT NOT NULL,
    notified_at TIMESTAMPTZ, -- when the requester was told, or NULL if not yet
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (request_id, user_id)
);

CREATE TABLE IF NOT EXISTS prayer_groups (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name TEXT NOT NULL,
    owner_id BIGINT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- One row for each person in a group, including its owner.
CREATE TABLE IF NOT EXISTS group_members (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    group_id BIGINT NOT NULL REFERENCES prayer_groups (id) ON DELETE CASCADE,
    user_id BIGINT NOT NULL,
    user_name TEXT NOT NULL,
    can_manage BOOLEAN NOT NULL, -- may add and remove people; the owner always may
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (group_id, user_id)
);

-- The groups that a request is shared with.
CREATE TABLE IF NOT EXISTS request_groups (
    request_id BIGINT NOT NULL REFERENCES requests (id) ON DELETE CASCADE,
    group_id BIGINT NOT NULL REFERENCES prayer_groups (id) ON DELETE CASCADE,
    PRIMARY KEY (request_id, group_id)
);

-- One row for each person who wants to hear about a request.
CREATE TABLE IF NOT EXISTS follows (
    request_id BIGINT NOT NULL REFERENCES requests (id) ON DELETE CASCADE,
    user_id BIGINT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (request_id, user_id)
);

-- How a request is going, as told by its requester.
CREATE TABLE IF NOT EXISTS request_updates (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    request_id BIGINT NOT NULL REFERENCES requests (id) ON DELETE CASCADE,
    key UUID NOT NULL, -- made up by the page, so that trying again can't add it twice
    text TEXT NOT NULL, -- empty once the requester has deleted it
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (request_id, key)
)
"""

# Columns added after their table went live, so each needs a DEFAULT or may be NULL.
NEW_COLUMNS = [
    # Longer details, shown when a request is opened. Empty if there are none.
    ("requests", "description", "TEXT NOT NULL DEFAULT ''"),
    # Whether it was a written or voice prayer. The words or recording are not saved.
    ("prayers", "personal", "BOOLEAN NOT NULL DEFAULT false"),
]


@contextmanager
def open_db() -> Iterator[psycopg.Connection]:
    """Connect to the database, and save the changes only if the block succeeds.

    Use it inside a route, not as a FastAPI dependency. A dependency can save in a
    different worker thread, and many saves at once then block each other.
    """
    with psycopg.connect(
        os.environ["DATABASE_URL"],
        row_factory=dict_row,
        # Neon shares its connections between requests, so statements can't be kept.
        prepare_threshold=None,
        connect_timeout=10,
    ) as db:
        yield db


def create_tables() -> None:
    with open_db() as db:
        # Two servers may start at once, so the second waits for the first.
        db.execute("SELECT pg_advisory_xact_lock(1)")
        db.execute(CREATE_TABLES)
        for table, column, definition in NEW_COLUMNS:
            # Checked first, because ALTER TABLE makes everyone else wait for the table,
            # even when there is nothing to add.
            if not db.execute(
                "SELECT 1 FROM information_schema.columns WHERE table_name = %s"
                " AND column_name = %s AND table_schema = current_schema()",
                (table, column),
            ).fetchone():
                db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
