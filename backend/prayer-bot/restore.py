"""Puts a backup into the empty database that DATABASE_URL points to.

Usage: uv run --env-file .env restore.py <backup file>
"""

import json
import sys
from pathlib import Path

from psycopg import sql
from psycopg.types.json import Jsonb

from database import TABLES, create_tables, open_db


def restore(tables: dict[str, list[dict]]) -> None:
    """Add every row, or none if anything goes wrong."""
    if unknown := tables.keys() - set(TABLES):
        raise SystemExit(f"This code doesn't know these tables: {', '.join(unknown)}")
    create_tables()
    with open_db() as db:
        for table in TABLES:
            name = sql.Identifier(table)
            # Stops new requests from being added while this runs.
            db.execute(sql.SQL("LOCK TABLE {} IN EXCLUSIVE MODE").format(name))
            if db.execute(sql.SQL("SELECT 1 FROM {} LIMIT 1").format(name)).fetchone():
                raise SystemExit(f"Nothing restored: {table} is not empty.")
        for table in TABLES:
            restore_table(db, table, tables.get(table, []))


def restore_table(db, table: str, rows: list[dict]) -> None:
    if not rows:
        return
    name = sql.Identifier(table)
    # Only the columns in the backup, so columns added since then get their default.
    columns = sql.SQL(", ").join(map(sql.Identifier, rows[0]))
    db.execute(
        sql.SQL(
            "INSERT INTO {name} ({columns}) OVERRIDING SYSTEM VALUE"
            " SELECT {columns} FROM jsonb_populate_recordset(NULL::{name}, %s)"
        ).format(name=name, columns=columns),
        (Jsonb(rows),),
    )
    if "id" in rows[0]:
        # New rows must continue after the restored ids.
        db.execute(
            sql.SQL(
                "SELECT setval(pg_get_serial_sequence(%s, 'id'), max(id)) FROM {}"
            ).format(name),
            (table,),
        )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    backup = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    restore(backup)
    print("Restored:", {table: len(rows) for table, rows in backup.items()})
