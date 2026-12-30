"""Tests for written and voice prayers, with a fake Telegram server."""

import pytest

from conftest import TOKEN
from database import open_db
from test_prayer_requests import URL, login
from test_prayers import add, pray, telegram  # noqa: F401 (telegram is a fixture)

# Not real sound. The server only looks at how the file starts.
OGG = b"OggS made-up sound \r\n\x00\xff"
MP4 = b"\x00\x00\x00\x1cftypM4A made-up sound"


def write(client, request_id, text, user_id=2):
    url = f"{URL}/{request_id}/prayers"
    return client.post(url, json={"text": text}, headers=login(user_id))


def record(client, request_id, user_id=2, content=OGG, kind="audio/ogg"):
    headers = {**login(user_id), "Content-Type": kind}
    url = f"{URL}/{request_id}/voice-prayer"
    return client.post(url, content=content, headers=headers)


def calls(telegram, method):  # noqa: F811
    return [body for path, body in telegram.sent if path == f"/bot{TOKEN}/{method}"]


def prayer_count(client):
    return client.get(URL, headers=login(1)).json()[0]["prayer_count"]


def test_written_prayer_reaches_the_requester_without_a_name(client, telegram):  # noqa: F811
    request_id = add(client)
    assert write(client, request_id, "  Lord, <b>help</b> 😀  ").status_code == 204
    [sent] = calls(telegram, "sendMessage")
    assert sent["chat_id"] == 1
    assert sent["text"] == (
        "Someone wrote a prayer for you!\n\nYour request: “Secret words”"
        "\n\nTheir words:\nLord, <b>help</b> 😀"
    )
    assert "parse_mode" not in sent and "User 2" not in str(sent)
    assert prayer_count(client) == 1
    # Once for each person, so nobody can keep sending messages.
    assert write(client, request_id, "Again").status_code == 409
    assert len(telegram.sent) == 1


def test_words_are_not_saved(client, telegram):  # noqa: F811
    write(client, add(client), "Private words")
    with open_db() as db:
        assert "Private words" not in str(db.execute("SELECT * FROM prayers").fetchall())


@pytest.mark.parametrize("text", ["", "   ", "a" * 2001])
def test_refuses_empty_and_too_long(client, telegram, text):  # noqa: F811
    assert write(client, add(client), text).status_code == 422
    assert telegram.sent == []


def test_longest_message_fits(client, telegram):  # noqa: F811
    new = {"text": "r" * 1000, "visibility": "public", "anonymous": False}
    request_id = client.post(URL, json=new, headers=login(1)).json()["id"]
    assert write(client, request_id, "a" * 2000).status_code == 204
    assert len(telegram.sent[0][1]["text"]) < 4096


def test_failed_delivery_can_be_tried_again(client, telegram):  # noqa: F811
    request_id = add(client)
    telegram.status = 403
    assert write(client, request_id, "Words").status_code == 502
    assert prayer_count(client) == 0
    telegram.status = 200
    assert write(client, request_id, "Words").status_code == 204
    assert prayer_count(client) == 1


def test_no_answer_from_telegram_is_not_sent_twice(client, telegram, monkeypatch):  # noqa: F811
    monkeypatch.setattr("telegram_notify.TIMEOUT_SECONDS", 0.2)
    telegram.delay = 0.6
    request_id = add(client)
    first = write(client, request_id, "Words")
    assert first.status_code == 504 and "can't tell" in first.json()["detail"]
    assert prayer_count(client) == 1
    assert write(client, request_id, "Words").status_code == 409
    assert len(telegram.sent) == 1


@pytest.mark.parametrize("send", [lambda *a: write(*a[:2], "Words", a[2]), record])
def test_refuses_own_private_and_missing(client, telegram, send):  # noqa: F811
    assert send(client, add(client), 1).status_code == 404
    assert send(client, add(client, "only_me"), 2).status_code == 404
    assert send(client, 999999, 2).status_code == 404
    assert telegram.sent == []


def test_does_not_delay_the_next_count(client, telegram):  # noqa: F811
    request_id = add(client)
    write(client, request_id, "Words")
    pray(client, request_id, 3)
    assert calls(telegram, "sendMessage")[-1]["text"] == "1 more person prayed for you!"


def test_voice_prayer(client, telegram):  # noqa: F811
    request_id = add(client)
    for content, kind in [(OGG, "audio/ogg"), (MP4, "audio/mp4")]:
        user_id = 2 if kind == "audio/ogg" else 3
        assert record(client, request_id, user_id, content, kind).status_code == 204
        form = calls(telegram, "sendVoice")[-1]
        assert content in form and kind.encode() in form
        assert b'name="chat_id"\r\n\r\n1\r\n' in form
        caption = "Someone recorded a prayer for you!\n\nYour request: “Secret words”"
        assert caption.encode() in form
        assert f"User {user_id}".encode() not in form
    assert prayer_count(client) == 2
    assert record(client, request_id).status_code == 409
    assert len(calls(telegram, "sendVoice")) == 2


def test_telegram_error_is_not_sent_twice(client, telegram):  # noqa: F811
    request_id = add(client)
    telegram.status = 504
    assert record(client, request_id).status_code == 504
    assert record(client, request_id).status_code == 409


def test_refused_voice_prayer_can_be_tried_again(client, telegram):  # noqa: F811
    request_id = add(client)
    telegram.status = 400
    assert record(client, request_id).status_code == 502
    assert prayer_count(client) == 0
    telegram.status = 200
    assert record(client, request_id).status_code == 204


@pytest.mark.parametrize(
    ("content", "kind", "status"),
    [
        (b"<html>", "audio/ogg", 415),
        (OGG, "audio/mp4", 415),
        (OGG, "text/html", 415),
        (OGG, "application/octet-stream", 415),
        (OGG + b"a" * 4_000_000, "audio/ogg", 413),
        (b"", "audio/ogg", 422),
        (b"{}", "application/json", 422),
    ],
)
def test_refuses_other_files(client, telegram, content, kind, status):  # noqa: F811
    answer = record(client, add(client), 2, content, kind)
    assert answer.status_code == status and telegram.sent == []


def test_voice_prayer_needs_a_sign_in(client, telegram):  # noqa: F811
    url = f"{URL}/{add(client)}/voice-prayer"
    assert client.post(url, content=OGG).status_code == 401
