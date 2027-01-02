"""Tests for how many requests and prayers one person can send."""

from concurrent.futures import ThreadPoolExecutor

import pytest

from database import open_db
from limits import (
    MAX_NEW_REQUESTS_A_DAY,
    MAX_PERSONAL_PRAYERS_A_DAY,
    MAX_PUBLIC_REQUESTS,
    TOO_MANY_PRAYERS,
    TOO_MANY_PUBLIC,
    TOO_MANY_REQUESTS,
    TOO_MANY_UPDATES,
)
from test_personal_prayers import record, write
from test_prayer_requests import URL, body, login
from test_prayers import pray, telegram  # noqa: F401 (telegram is a fixture)


def add(client, visibility="only_me", user_id=1):
    return client.post(URL, json=body("Text", visibility), headers=login(user_id))


def edit(client, request_id, visibility):
    url = f"{URL}/{request_id}"
    return client.put(url, json=body("New", visibility), headers=login(1))


def save_public_requests(count, user_id=1) -> list[int]:
    """Save them directly, as if they were from before the limits."""
    with open_db() as db:
        rows = db.execute(
            "INSERT INTO requests (user_id, user_name, text, visibility, anonymous,"
            " created_at) SELECT %s, 'Ana', 'Old', 'public', true,"
            " now() - interval '2 days' FROM generate_series(1, %s) RETURNING id",
            (user_id, count),
        ).fetchall()
    return [row["id"] for row in rows]


def test_messages_do_not_tell_the_numbers():
    messages = TOO_MANY_REQUESTS + TOO_MANY_PUBLIC + TOO_MANY_PRAYERS + TOO_MANY_UPDATES
    assert not any(character.isdigit() for character in messages)


def test_new_requests_in_a_day(client):
    for _ in range(MAX_NEW_REQUESTS_A_DAY):
        assert add(client).status_code == 201
    refused = add(client)
    assert refused.status_code == 429 and refused.json()["detail"] == TOO_MANY_REQUESTS
    assert add(client, user_id=2).status_code == 201
    with open_db() as db:
        db.execute("UPDATE requests SET created_at = created_at - interval '25 hours'")
    assert add(client).status_code == 201


def test_public_requests_at_a_time(client):
    ids = [add(client, "public").json()["id"] for _ in range(MAX_PUBLIC_REQUESTS)]
    refused = add(client, "public")
    assert refused.status_code == 429 and refused.json()["detail"] == TOO_MANY_PUBLIC
    assert add(client, "public", user_id=2).status_code == 201

    # A private one can still be added, but not shared with everyone afterwards.
    private = add(client).json()["id"]
    assert edit(client, private, "public").status_code == 429
    assert client.get(URL, headers=login(1)).json()[0]["text"] == "Text"
    assert edit(client, private, "only_me").status_code == 200

    # Those already shared can be edited, and hiding or deleting one makes room.
    assert edit(client, ids[0], "public").status_code == 200
    assert edit(client, ids[0], "only_me").status_code == 200
    assert edit(client, private, "public").status_code == 200
    client.delete(f"{URL}/{ids[1]}", headers=login(1))
    assert add(client, "public").status_code == 201


def test_more_public_requests_from_before_the_limit_stay(client):
    ids = save_public_requests(MAX_PUBLIC_REQUESTS + 5)
    assert len(client.get(f"{URL}/public", headers=login(2)).json()) == len(ids)
    assert edit(client, ids[0], "public").status_code == 200
    assert add(client, "public").status_code == 429


def test_personal_prayers_in_a_day(client, telegram):  # noqa: F811
    ids = save_public_requests(MAX_PERSONAL_PRAYERS_A_DAY + 2)
    for request_id in ids[2:]:
        send = record if request_id % 2 else write
        extra = () if send is record else ("Words",)
        assert send(client, request_id, *extra).status_code == 204
    for refused in (write(client, ids[0], "Words"), record(client, ids[0])):
        assert refused.status_code == 429 and refused.json()["detail"] == TOO_MANY_PRAYERS
    assert len(telegram.sent) == MAX_PERSONAL_PRAYERS_A_DAY

    # The page needs to know that this one was counted, not that it is one too many.
    assert write(client, ids[-1], "Words").status_code == 409
    assert write(client, ids[0], "Words", 3).status_code == 204
    # The refused prayer was not saved, so a tap still counts.
    assert pray(client, ids[1]) == 204
    with open_db() as db:
        assert not db.execute(
            "SELECT FROM prayers WHERE request_id = %s AND user_id = 2", (ids[0],)
        ).fetchone()
        db.execute("UPDATE prayers SET created_at = created_at - interval '25 hours'")
    assert write(client, ids[0], "Words").status_code == 204


def test_taps_and_refused_prayers_do_not_count(client, telegram):  # noqa: F811
    ids = save_public_requests(MAX_PERSONAL_PRAYERS_A_DAY + 5)
    for request_id in ids[1:]:
        assert pray(client, request_id) == 204
    telegram.status = 403
    for _ in range(MAX_PERSONAL_PRAYERS_A_DAY + 1):
        assert write(client, ids[0], "Words").status_code == 502
    telegram.status = 200
    assert write(client, ids[0], "Words").status_code == 204


@pytest.mark.parametrize(
    ("visibility", "limit"),
    [("only_me", MAX_NEW_REQUESTS_A_DAY), ("public", MAX_PUBLIC_REQUESTS)],
)
def test_many_new_requests_at_once(client, visibility, limit):
    with ThreadPoolExecutor(15) as pool:
        answers = list(pool.map(lambda _: add(client, visibility).status_code, range(40)))
    assert answers.count(201) == limit and answers.count(429) == 40 - limit


def test_many_edits_at_once(client):
    ids = [add(client).json()["id"] for _ in range(MAX_NEW_REQUESTS_A_DAY)]
    with ThreadPoolExecutor(15) as pool:
        answers = list(pool.map(lambda id: edit(client, id, "public").status_code, ids))
    assert answers.count(200) == MAX_PUBLIC_REQUESTS


def test_many_prayers_at_once(client, telegram):  # noqa: F811
    ids = save_public_requests(MAX_PERSONAL_PRAYERS_A_DAY + 10)
    with ThreadPoolExecutor(15) as pool:
        answers = list(pool.map(lambda id: write(client, id, "Words").status_code, ids))
    assert answers.count(204) == MAX_PERSONAL_PRAYERS_A_DAY
    assert len(telegram.sent) == MAX_PERSONAL_PRAYERS_A_DAY
