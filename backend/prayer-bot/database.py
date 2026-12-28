"""Stores prayer requests in a SQLite file."""

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

SCHEMA = """
CREATE TABLE IF NOT EXISTS requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    user_name TEXT NOT NULL,
    text TEXT NOT NULL,
    visibility TEXT NOT NULL,
    anonymous INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
)
"""


@contextmanager
def open_db() -> Iterator[sqlite3.Connection]:
    """Open the database, and save the changes only if the block succeeds.

    Use it inside a route, not as a FastAPI dependency. A dependency can save in a
    different worker thread, and many saves at once then block each other.
    """
    db = sqlite3.connect(os.environ.get("DATABASE_PATH") or "prayers.db")
    db.row_factory = sqlite3.Row
    try:
        with db:
            db.execute(SCHEMA)
            yield db
    finally:
        db.close()
