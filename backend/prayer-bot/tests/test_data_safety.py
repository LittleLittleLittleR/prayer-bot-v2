"""Tests that backups can be restored, and that updates keep the data already saved."""

import json
from types import SimpleNamespace

import pytest

import backup
from database import TABLES, create_tables, open_db
from restore import restore

ADD_REQUEST = (
    "INSERT INTO requests (user_id, user_name, text, visibility, anonymous)"
    " VALUES (%s, 'Ana', %s, 'only_me', true)"
)

# The table as it was when the bot went live on 29 December 2026. Never edit this: it
# stands for the data people already have.
FIRST_LIVE_TABLE = """
CREATE TABLE requests (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id BIGINT NOT NULL,
    user_name TEXT NOT NULL,
    text TEXT NOT NULL,
    visibility TEXT NOT NULL,
    anonymous BOOLEAN NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
)
"""


class FakeStore:
    """Stands in for the Vercel Blob store."""

    def __init__(self):
        self.files = {}

    def put_blob(self, name, body, access, content_type):
        assert access == "private"
        self.files[name] = body

    def query_blobs(self, prefix):
        return [SimpleNamespace(pathname=name) for name in self.files]

    def delete_blob(self, names):
        for name in names:
            del self.files[name]


@pytest.fixture
def store(monkeypatch):
    fake = FakeStore()
    monkeypatch.setattr(backup, "blob", fake)
    monkeypatch.setenv("CRON_SECRET", "made-up-secret")
    return fake


def run_backup(client, secret="made-up-secret"):
    return client.get("/api/backup", headers={"Authorization": f"Bearer {secret}"})


def all_requests() -> list[dict]:
    with open_db() as db:
        return db.execute("SELECT * FROM requests ORDER BY id").fetchall()


def everything() -> dict[str, list[dict]]:
    """Every row of every table, in a fixed order."""
    with open_db() as db:
        return {
            table: db.execute(f"SELECT * FROM {table} ORDER BY 1, 2").fetchall()
            for table in TABLES
        }


def test_backup_can_be_restored(client, store, empty_database_url, monkeypatch):
    with open_db() as db:
        db.execute(ADD_REQUEST, (2**40, 'Emoji 🙏, "quotes",\nnew line and \\ slash'))
        db.execute(ADD_REQUEST, (2, "Deleted"))
        db.execute(ADD_REQUEST, (2, "Last"))
        db.execute("DELETE FROM requests WHERE text = 'Deleted'")
        db.execute(
            "INSERT INTO prayers (request_id, user_id, notified_at)"
            " SELECT max(id), 5, now() FROM requests"
        )
        db.execute(
            "INSERT INTO prayer_groups (name, owner_id) VALUES ('Youth', 2)"
        )
        db.execute("INSERT INTO users VALUES (2, 'Ana', 'ana', 1)")
        db.execute(
            "INSERT INTO group_members (group_id, user_id, user_name, can_manage)"
            " SELECT id, 2, 'Ana', true FROM prayer_groups"
        )
        db.execute(
            "INSERT INTO request_groups SELECT max(r.id), max(g.id)"
            " FROM requests AS r, prayer_groups AS g"
        )
        db.execute("INSERT INTO follows SELECT max(id), 5 FROM requests")
        db.execute(
            "INSERT INTO request_updates (request_id, key, text)"
            " SELECT max(id), gen_random_uuid(), 'Going well' FROM requests"
        )
    before = everything()
    assert all(before.values())
    assert run_backup(client).status_code == 200
    [saved] = store.files.values()

    monkeypatch.setenv("DATABASE_URL", empty_database_url)
    restore(json.loads(saved))

    assert everything() == before
    with open_db() as db:
        db.execute(ADD_REQUEST, (3, "New"))
    assert all_requests()[-1]["id"] == before["requests"][-1]["id"] + 1


def test_first_backups_can_be_restored(
    client, store, empty_database_url, monkeypatch
):
    with open_db() as db:
        db.execute(ADD_REQUEST, (1, "Old"))
    run_backup(client)
    [saved] = map(json.loads, store.files.values())
    saved = {"requests": saved["requests"]}  # the only table at first

    monkeypatch.setenv("DATABASE_URL", empty_database_url)
    del saved["requests"][0]["description"]
    restore(saved)

    assert [row["text"] for row in all_requests()] == ["Old"]
    assert everything()["prayers"] == []


def test_restore_refuses_a_database_with_data(client):
    with open_db() as db:
        db.execute(ADD_REQUEST, (1, "Keep me"))

    with pytest.raises(SystemExit, match="not empty"):
        restore({"requests": []})
    assert [row["text"] for row in all_requests()] == ["Keep me"]


def test_only_the_schedule_can_start_a_backup(client, store, monkeypatch):
    assert run_backup(client, "wrong").status_code == 401
    assert client.get("/api/backup").status_code == 401
    monkeypatch.delenv("CRON_SECRET")
    assert run_backup(client, "").status_code == 401
    assert store.files == {}


def test_keeps_the_newest_copies(client, store):
    old = [f"backups/2026-01-{day:02}-190000.json" for day in range(1, 31)]
    store.files = dict.fromkeys(old, b"{}")

    run_backup(client)

    assert len(store.files) == backup.COPIES_TO_KEEP
    assert old[0] not in store.files
    assert old[1] in store.files


def test_every_table_is_backed_up(client):
    with open_db() as db:
        rows = db.execute(
            "SELECT table_name FROM information_schema.tables"
            " WHERE table_schema = 'public'"
        ).fetchall()
    assert {row["table_name"] for row in rows} == set(TABLES)


def test_update_keeps_existing_requests(empty_database_url, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", empty_database_url)
    with open_db() as db:
        db.execute(FIRST_LIVE_TABLE)
        db.execute(ADD_REQUEST, (1, "Saved before the update"))
    [before] = all_requests()

    create_tables()
    create_tables()

    [after] = all_requests()
    assert after.items() >= before.items()
    assert after["description"] == ""
