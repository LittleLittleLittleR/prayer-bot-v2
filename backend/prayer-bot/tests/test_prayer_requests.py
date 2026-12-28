"""API tests. They sign initData with a made-up token, so no real bot is needed."""

import hashlib
import hmac
import json
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient

from main import app

TOKEN = "123456:made-up-token-for-tests"
URL = "/api/prayer-requests"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", TOKEN)
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))
    return TestClient(app)


def sign(fields: dict, token: str = TOKEN) -> dict:
    """Build the header the Mini App sends, signed the way Telegram signs it."""
    check_string = "\n".join(f"{key}={fields[key]}" for key in sorted(fields))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    signature = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    return {"Authorization": "tma " + urlencode({**fields, "hash": signature})}


def login(user_id: int = 1, age: int = 0, token: str = TOKEN) -> dict:
    user = json.dumps({"id": user_id, "first_name": "Grace 🙏"})
    return sign({"user": user, "auth_date": str(int(time.time()) - age)}, token)


def test_add_and_view(client):
    first = client.post(URL, json={"text": "  For my family 🙏  "}, headers=login())
    assert first.status_code == 201
    assert first.json()["text"] == "For my family 🙏"
    second = client.post(URL, json={"text": "For exams"}, headers=login())

    listed = client.get(URL, headers=login()).json()
    assert listed == [second.json(), first.json()]


def test_users_cannot_see_each_others_requests(client):
    client.post(URL, json={"text": "Private"}, headers=login(1))

    assert client.get(URL, headers=login(2)).json() == []
    assert len(client.get(URL, headers=login(1)).json()) == 1


@pytest.mark.parametrize("text", ["", "   ", "x" * 1001, None])
def test_rejects_bad_text(client, text):
    assert client.post(URL, json={"text": text}, headers=login()).status_code == 422
    assert client.get(URL, headers=login()).json() == []


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "tma "},
        {"Authorization": "tma user=%7B%22id%22%3A1%7D&hash=abc"},
        {"Authorization": login()["Authorization"].replace("tma ", "Bearer ")},
        {"Authorization": login(1)["Authorization"].replace("%22id%22%3A+1", "%22id%22%3A+2")},
        login(token="999:another-bot"),
        login(age=25 * 60 * 60),
        login(age=-60 * 60),
        sign({"user": '{"id": 1}'}),
        sign({"user": '{"id": 1}', "auth_date": "soon"}),
        sign({"user": "[]", "auth_date": str(int(time.time()))}),
        sign({"auth_date": str(int(time.time()))}),
    ],
    ids=[
        "no header", "empty", "forged", "wrong scheme", "changed user", "other bot",
        "expired", "from the future", "no date", "bad date", "bad user", "no user",
    ],
)
def test_rejects_bad_sign_in(client, headers):
    assert client.get(URL, headers=headers).status_code == 401


def test_refuses_everyone_when_token_is_missing(client, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "")
    assert client.get(URL, headers=login(token="")).status_code == 503


def test_many_saves_at_once_all_succeed(client):
    def save(number: int) -> int:
        return client.post(URL, json={"text": str(number)}, headers=login()).status_code

    # The "with" keeps one event loop, and so one shared pool of worker threads.
    with client, ThreadPoolExecutor(60) as pool:
        assert set(pool.map(save, range(60))) == {201}
    assert len(client.get(URL, headers=login()).json()) == 60
