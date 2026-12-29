"""Saves a copy of the database in a private Vercel Blob store.

vercel.json tells Vercel to call /api/backup every night, which runs save_backup. To put
a copy back, see restore.py.
"""

import json
from datetime import UTC, datetime

from psycopg import IsolationLevel, sql
from vercel.blob import sync as blob

from database import TABLES, open_db

FOLDER = "backups/"
COPIES_TO_KEEP = 30


def read_tables() -> dict[str, list[dict]]:
    """Return every row of every table, all from the same moment."""
    with open_db() as db:
        db.isolation_level = IsolationLevel.REPEATABLE_READ
        db.read_only = True
        return {
            table: [
                row["data"]
                for row in db.execute(
                    sql.SQL("SELECT to_jsonb(t) AS data FROM {} AS t").format(
                        sql.Identifier(table)
                    )
                )
            ]
            for table in TABLES
        }


def save_backup() -> None:
    tables = read_tables()
    name = f"{FOLDER}{datetime.now(UTC):%Y-%m-%d-%H%M%S}.json"
    blob.put_blob(
        name,
        json.dumps(tables, ensure_ascii=False).encode(),
        access="private",
        content_type="application/json",
    )

    # Runs only after the new copy is saved. It keeps a number of copies, not a number
    # of days, so old copies stay if the backups ever stop working.
    copies = sorted(copy.pathname for copy in blob.query_blobs(prefix=FOLDER))
    if old := copies[:-COPIES_TO_KEEP]:
        blob.delete_blob(old)

    # Only counts, because logs must never hold anyone's prayers.
    print(f"Saved {name}:", {table: len(rows) for table, rows in tables.items()})
