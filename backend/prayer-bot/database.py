"""Stores prayer requests in a Postgres database."""

import os
from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row

# Every table, for backups. A table that refers to another goes after it.
TABLES = ["requests", "prayers"]

# This runs on the live database each time the server starts, so it must never remove
# or empty anything. To change a table that exists, add an ALTER TABLE that is safe to
# repeat, such as ADD COLUMN IF NOT EXISTS with a DEFAULT.
CREATE_TABLES = """
CREATE TABLE IF NOT EXISTS requests (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id BIGINT NOT NULL,
    user_name TEXT NOT NULL,
    text TEXT NOT NULL,
    visibility TEXT NOT NULL,
    anonymous BOOLEAN NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Longer details, shown when a request is opened. Empty if there are none.
ALTER TABLE requests ADD COLUMN IF NOT EXISTS description TEXT NOT NULL DEFAULT '';

-- One row for each person who prayed for a request.
CREATE TABLE IF NOT EXISTS prayers (
    request_id BIGINT NOT NULL REFERENCES requests (id) ON DELETE CASCADE,
    user_id BIGINT NOT NULL,
    notified_at TIMESTAMPTZ, -- when the requester was told, or NULL if not yet
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (request_id, user_id)
)
"""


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
