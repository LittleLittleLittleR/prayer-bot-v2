"""Tests for sending a prayer, with a fake Telegram server."""

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from time import sleep

import pytest

import telegram_notify
from conftest import TOKEN
from database import create_tables, open_db
from test_prayer_requests import URL, body, login


@pytest.fixture
def telegram(monkeypatch):
    """Record what the bot sends. Change status or delay to imitate a problem."""

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            data = self.rfile.read(int(self.headers["Content-Length"]))
            is_json = self.headers["Content-Type"] == "application/json"
            server.sent.append((self.path, json.loads(data) if is_json else data))
            sleep(server.delay)
            self.send_response(server.status)
            self.end_headers()

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.sent, server.status, server.delay = [], 200, 0
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    monkeypatch.setattr(
        telegram_notify, "API_URL", f"http://127.0.0.1:{server.server_port}"
    )
    yield server
    server.shutdown()


def add(client, visibility="public", anonymous=False, user_id=1):
    new = body("Secret words", visibility, anonymous)
    return client.post(URL, json=new, headers=login(user_id)).json()["id"]


def pray(client, request_id, user_id=2):
    url = f"{URL}/{request_id}/prayers"
    return client.post(url, headers=login(user_id)).status_code


def test_prayer_is_saved_and_requester_told(client, telegram):
    request_id = add(client, anonymous=True)
    assert pray(client, request_id) == 204
    [(path, message)] = telegram.sent
    assert path == f"/bot{TOKEN}/sendMessage"
    assert message["chat_id"] == 1
    assert message["text"] == "1 person prayed for you!"
    assert "Secret" not in message["text"] and "User" not in message["text"]
    assert client.get(URL, headers=login(1)).json()[0]["prayer_count"] == 1
    [seen] = client.get(f"{URL}/public", headers=login(2)).json()
    assert (seen["prayed"], seen["prayer_count"], seen["name"]) == (True, None, None)
    [seen] = client.get(f"{URL}/public", headers=login(3)).json()
    assert seen["prayed"] is False


def test_twice_counts_once(client, telegram):
    request_id = add(client)
    assert [pray(client, request_id), pray(client, request_id)] == [204, 204]
    assert len(telegram.sent) == 1
    assert client.get(URL, headers=login(1)).json()[0]["prayer_count"] == 1


def test_one_message_an_hour(client, telegram):
    request_id = add(client)
    with ThreadPoolExecutor(10) as pool:
        assert set(pool.map(lambda n: pray(client, request_id, n), range(2, 12))) == {204}
    assert len(telegram.sent) == 1
    with open_db() as db:
        an_hour_passes = "UPDATE prayers SET notified_at = notified_at - interval '2 hours'"
        db.execute(an_hour_passes)
    pray(client, request_id, 50)
    # 9 of the first 10 came after the first message, and now 1 more.
    assert telegram.sent[1][1]["text"] == "10 more people prayed for you!"
    with open_db() as db:
        db.execute(an_hour_passes)
    pray(client, request_id, 51)
    assert telegram.sent[2][1]["text"] == "1 more person prayed for you!"
    assert client.get(URL, headers=login(1)).json()[0]["prayer_count"] == 12


def test_refuses_own_private_and_missing(client, telegram):
    assert pray(client, add(client), 1) == 404
    assert pray(client, add(client, "only_me")) == 404
    assert pray(client, 999999) == 404
    assert telegram.sent == []


@pytest.mark.parametrize("status", [400, 403, 429, 500])
def test_telegram_refusal_keeps_the_prayer(client, telegram, status, caplog):
    telegram.status = status
    request_id = add(client)
    assert pray(client, request_id) == 204
    assert client.get(URL, headers=login(1)).json()[0]["prayer_count"] == 1
    assert str(status) in caplog.text
    assert TOKEN not in caplog.text and "Secret" not in caplog.text


def test_slow_telegram_keeps_the_prayer(client, telegram, monkeypatch, caplog):
    monkeypatch.setattr(telegram_notify, "TIMEOUT_SECONDS", 0.2)
    telegram.delay = 1
    request_id = add(client)
    assert pray(client, request_id) == 204
    assert client.get(URL, headers=login(1)).json()[0]["prayer_count"] == 1
    assert "sendMessage failed" in caplog.text


def test_delete_removes_prayers(client, telegram):
    request_id = add(client)
    pray(client, request_id)
    assert client.delete(f"{URL}/{request_id}", headers=login(1)).status_code == 204
    with open_db() as db:
        assert db.execute("SELECT count(*) AS n FROM prayers").fetchone()["n"] == 0


def test_adds_table_to_an_existing_database(client, telegram):
    request_id = add(client)
    with open_db() as db:
        db.execute("DROP TABLE prayers")
    create_tables()
    assert pray(client, request_id) == 204
