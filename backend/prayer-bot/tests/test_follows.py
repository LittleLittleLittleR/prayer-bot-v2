"""Tests for following a request: who gets its updates, and what they may reveal."""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest

import follows
import telegram_notify
from database import create_tables, open_db
from follows import SENDERS
from limits import MAX_UPDATES_A_DAY, TOO_MANY_UPDATES
from test_groups import add as add_member
from test_groups import create, open_app, remove
from test_prayer_requests import URL, body, login
from test_prayers import add, telegram  # noqa: F401 (telegram is a fixture)


@pytest.fixture(autouse=True)
def no_pause(monkeypatch):
    monkeypatch.setattr(telegram_notify, "PAUSE_SECONDS", 0)


def follow(client, request_id, user_id=2) -> int:
    return client.put(f"{URL}/{request_id}/follow", headers=login(user_id)).status_code


def unfollow(client, request_id, user_id=2) -> int:
    url = f"{URL}/{request_id}/follow"
    return client.delete(url, headers=login(user_id)).status_code


def post(client, request_id, text="It went well", user_id=1, key=None):
    url = f"{URL}/{request_id}/updates"
    return client.post(url, json={"text": text, "key": key or str(uuid4())}, headers=login(user_id))


def delete(client, request_id, update_id, user_id=1) -> int:
    url = f"{URL}/{request_id}/updates/{update_id}"
    return client.delete(url, headers=login(user_id)).status_code


def listed(client, source="", user_id=1) -> list[dict]:
    return client.get(URL + source, headers=login(user_id)).json()


def edit(client, request_id, visibility, group_ids=()):
    new = body("Secret words", visibility) | {"group_ids": list(group_ids)}
    edited = client.put(f"{URL}/{request_id}", json=new, headers=login(1))
    assert edited.status_code == 200


def receivers(telegram) -> list[int]:  # noqa: F811
    return sorted(message["chat_id"] for _, message in telegram.sent)


def share_with_group(client, *members) -> tuple[int, int]:
    """Return a group with these members, and a request shared with it."""
    group_id = create(client)["id"]
    for user_id in members:
        assert add_member(client, group_id, user_id) == 204
    new = body("Secret words", "groups") | {"group_ids": [group_id]}
    added = client.post(URL, json=new, headers=login(1))
    return group_id, added.json()["id"]


def test_followers_are_told_and_can_read_it(client, telegram):  # noqa: F811
    request_id = add(client)
    assert [follow(client, request_id, n) for n in (2, 3, 3)] == [204] * 3
    assert post(client, request_id, "  First  ").status_code == 204
    assert receivers(telegram) == [2, 3]
    assert telegram.sent[0][1]["text"] == (
        "There is an update on a prayer request you follow.\n\n"
        "The request: “Secret words”\n\nThe update:\nFirst"
    )
    post(client, request_id, "Second")

    for source, user_id in [("", 1), ("/followed", 2), ("/public", 4)]:
        [seen] = listed(client, source, user_id)
        assert [update["text"] for update in seen["updates"]] == ["Second", "First"]
        assert seen["followed"] is (user_id == 2)
    assert listed(client, "/followed", 4) == []


def test_unfollow(client, telegram):  # noqa: F811
    request_id = add(client)
    follow(client, request_id, 2)
    follow(client, request_id, 3)
    assert [unfollow(client, request_id, 2), unfollow(client, request_id, 2)] == [204, 204]
    post(client, request_id)
    assert receivers(telegram) == [3]
    assert listed(client, "/followed", 2) == []


def test_hidden_name_stays_hidden(client, telegram):  # noqa: F811
    request_id = add(client, anonymous=True)
    follow(client, request_id)
    post(client, request_id)
    assert "User" not in str(telegram.sent)
    [seen] = listed(client, "/followed", 2)
    assert seen["name"] is None and "User" not in str(seen)


def test_only_visible_requests_of_others_can_be_followed(client):
    _, shared = share_with_group(client, 2)
    assert follow(client, shared, 2) == 204
    assert follow(client, shared, 3) == 404
    assert follow(client, add(client, "only_me")) == 404
    assert follow(client, add(client), 1) == 404
    assert follow(client, 999999) == 404


def test_no_updates_once_made_private(client, telegram):  # noqa: F811
    request_id = add(client)
    follow(client, request_id)
    edit(client, request_id, "only_me")
    assert post(client, request_id).status_code == 204
    assert telegram.sent == []
    assert listed(client, "/followed", 2) == []
    assert unfollow(client, request_id) == 204


def test_no_updates_after_moving_to_another_group(client, telegram):  # noqa: F811
    _, request_id = share_with_group(client, 2, 3)
    follow(client, request_id, 2)
    follow(client, request_id, 3)
    other = create(client, "Other")["id"]
    add_member(client, other, 3)
    edit(client, request_id, "groups", [other])
    post(client, request_id)
    assert receivers(telegram) == [3]
    assert listed(client, "/followed", 2) == []


@pytest.mark.parametrize("leaves", [True, False])
def test_no_updates_after_leaving_the_group(client, telegram, leaves):  # noqa: F811
    group_id, request_id = share_with_group(client, 2, 3)
    follow(client, request_id, 2)
    follow(client, request_id, 3)
    if leaves:
        url = f"/api/groups/{group_id}/members/me"
        assert client.delete(url, headers=login(2)).status_code == 204
    else:
        assert remove(client, group_id, 2, by=1) == 204
    post(client, request_id)
    assert receivers(telegram) == [3]
    assert listed(client, "/followed", 2) == []


def test_no_updates_after_the_requester_leaves_the_group(client, telegram):  # noqa: F811
    group_id, request_id = share_with_group(client, 2)
    follow(client, request_id)
    client.delete(f"/api/groups/{group_id}/members/me", headers=login(1))
    assert post(client, request_id).status_code == 204
    assert telegram.sent == []


def test_only_the_requester_can_change_updates(client, telegram):  # noqa: F811
    request_id, other = add(client), add(client, user_id=2)
    follow(client, request_id)
    assert post(client, request_id, user_id=2).status_code == 404
    assert post(client, 999999).status_code == 404
    assert telegram.sent == []

    post(client, request_id)
    [update] = listed(client)[0]["updates"]
    assert delete(client, request_id, update["id"], user_id=2) == 404
    assert delete(client, other, update["id"], user_id=2) == 404
    assert listed(client)[0]["updates"] == [update]


@pytest.mark.parametrize("text", ["", "   ", "x" * 1001, "a\x00b"])
def test_refuses_bad_text(client, telegram, text):  # noqa: F811
    request_id = add(client)
    follow(client, request_id)
    assert post(client, request_id, text).status_code == 422
    assert telegram.sent == []


def test_longest_update_fits_in_a_message(client, telegram):  # noqa: F811
    new = body("r" * 1000, "public")
    request_id = client.post(URL, json=new, headers=login(1)).json()["id"]
    follow(client, request_id)
    assert post(client, request_id, "u" * 1000).status_code == 204
    assert len(telegram.sent[0][1]["text"]) < 4096


def test_deleted_update_is_erased(client, telegram):  # noqa: F811
    request_id = add(client)
    post(client, request_id, "Mistake")
    [update] = listed(client)[0]["updates"]
    assert delete(client, request_id, update["id"]) == 204
    assert delete(client, request_id, update["id"]) == 404
    assert listed(client)[0]["updates"] == []
    with open_db() as db:
        assert db.execute("SELECT text FROM request_updates").fetchall() == [{"text": ""}]


def test_limit_counts_all_requests_and_deleted_updates(client, telegram):  # noqa: F811
    first, second = add(client), add(client)
    follow(client, first)
    with ThreadPoolExecutor(10) as pool:
        calls = pool.map(lambda n: post(client, first).status_code, range(15))
        assert sorted(calls) == [204] * MAX_UPDATES_A_DAY + [429] * 5
    assert len(telegram.sent) == MAX_UPDATES_A_DAY
    newest = listed(client)[1]["updates"][0]
    assert delete(client, first, newest["id"]) == 204
    refused = post(client, second)
    assert refused.status_code == 429 and refused.json()["detail"] == TOO_MANY_UPDATES
    assert post(client, add(client, user_id=5), user_id=5).status_code == 204
    with open_db() as db:
        db.execute("UPDATE request_updates SET created_at = now() - interval '25 hours'")
    assert post(client, second).status_code == 204


@pytest.mark.parametrize("status", [403, 429, 500])
def test_telegram_refusal_keeps_the_update(client, telegram, status, caplog):  # noqa: F811
    telegram.status = status
    request_id = add(client)
    follow(client, request_id, 2)
    follow(client, request_id, 3)
    assert post(client, request_id).status_code == 204
    assert receivers(telegram) == [2, 3]  # one refusal doesn't stop the others
    assert len(listed(client)[0]["updates"]) == 1
    assert "It went well" not in caplog.text and "Secret" not in caplog.text


def test_deleting_the_request_deletes_everything(client, telegram):  # noqa: F811
    request_id = add(client)
    follow(client, request_id)
    post(client, request_id)
    assert client.delete(f"{URL}/{request_id}", headers=login(1)).status_code == 204
    with open_db() as db:
        for table in ("follows", "request_updates"):
            assert db.execute(f"SELECT * FROM {table}").fetchall() == []


def test_adds_tables_to_a_database_with_requests(client, telegram):  # noqa: F811
    open_app(client, 2)
    request_id = add(client)
    with open_db() as db:
        db.execute("DROP TABLE follows, request_updates")
    create_tables()
    assert [r["id"] for r in listed(client)] == [request_id]
    assert follow(client, request_id) == 204
    assert post(client, request_id).status_code == 204


def test_trying_again_posts_once(client, telegram):  # noqa: F811
    request_id = add(client)
    follow(client, request_id)
    key = str(uuid4())
    for _ in range(MAX_UPDATES_A_DAY + 1):  # also not refused by the limit
        assert post(client, request_id, key=key).status_code == 204
    assert len(telegram.sent) == len(listed(client)[0]["updates"]) == 1


def test_more_followers_than_senders(client, telegram):  # noqa: F811
    request_id = add(client)
    people = list(range(2, 3 + 2 * SENDERS))
    for user_id in people:
        follow(client, request_id, user_id)
    post(client, request_id)
    assert receivers(telegram) == people


@pytest.mark.parametrize("change", ["private", "unfollowed", "update deleted"])
def test_changes_while_sending(client, telegram, monkeypatch, change):  # noqa: F811
    request_id = add(client)
    last = SENDERS + 2
    for user_id in range(2, last + 1):
        follow(client, request_id, user_id)

    def send_then_change(*args):
        telegram_notify.notify_followers(*args)
        if change == "private":
            edit(client, request_id, "only_me")
        elif change == "unfollowed":
            unfollow(client, request_id, last)
        else:
            delete(client, request_id, listed(client)[0]["updates"][0]["id"])

    monkeypatch.setattr(follows, "notify_followers", send_then_change)
    assert post(client, request_id).status_code == 204
    assert receivers(telegram) == list(range(2, last))


def test_lists_only_the_newest_updates(client):
    request_id = add(client)
    with open_db() as db:
        db.execute(
            "INSERT INTO request_updates (request_id, key, text)"
            " SELECT %s, gen_random_uuid(), n::text FROM generate_series(1, 30) AS n",
            (request_id,),
        )
    updates = listed(client)[0]["updates"]
    assert [update["text"] for update in updates] == [str(n) for n in range(30, 10, -1)]
