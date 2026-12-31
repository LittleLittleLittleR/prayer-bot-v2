"""API tests. They sign initData with a made-up token, so no real bot is needed."""

import hashlib
import hmac
import json
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode

import pytest

from conftest import TOKEN

URL = "/api/prayer-requests"


def sign(fields: dict, token: str = TOKEN) -> dict:
    """Build the header the Mini App sends, signed the way Telegram signs it."""
    check_string = "\n".join(f"{key}={fields[key]}" for key in sorted(fields))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    signature = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    return {"Authorization": "tma " + urlencode({**fields, "hash": signature})}


def login(
    user_id: int = 1, age: int = 0, token: str = TOKEN, username: str | None = None
) -> dict:
    details = {"id": user_id, "first_name": f"User {user_id}"}
    if username:
        details["username"] = username
    user = json.dumps(details)
    return sign({"user": user, "auth_date": str(int(time.time()) - age)}, token)


def body(text, visibility="only_me", anonymous=False) -> dict:
    return {"text": text, "visibility": visibility, "anonymous": anonymous}


def test_add_and_view(client):
    first = client.post(URL, json=body("  For my family 🙏  "), headers=login())
    assert first.status_code == 201
    assert first.json()["text"] == "For my family 🙏"
    second = client.post(URL, json=body("For exams"), headers=login())

    listed = client.get(URL, headers=login()).json()
    assert listed == [second.json(), first.json()]


def test_users_cannot_see_each_others_requests(client):
    client.post(URL, json=body("Private"), headers=login(1))

    assert client.get(URL, headers=login(2)).json() == []
    assert len(client.get(URL, headers=login(1)).json()) == 1


def test_edit(client):
    request_id = client.post(URL, json=body("Exam"), headers=login()).json()["id"]
    changes = body("Exams", "public", anonymous=True)
    edited = client.put(f"{URL}/{request_id}", json=changes, headers=login())
    assert edited.status_code == 200
    assert client.get(URL, headers=login()).json() == [edited.json()]
    assert changes.items() <= edited.json().items()


def test_delete(client):
    request_id = client.post(URL, json=body("Done"), headers=login()).json()["id"]
    assert client.delete(f"{URL}/{request_id}", headers=login()).status_code == 204
    assert client.get(URL, headers=login()).json() == []
    assert client.delete(f"{URL}/{request_id}", headers=login()).status_code == 404


def test_edit_must_say_who_can_see_it(client):
    added = client.post(URL, json=body("Hi", "public", anonymous=True), headers=login())
    url = f"{URL}/{added.json()['id']}"
    changes = {"text": "Hi again", "visibility": "public"}
    assert client.put(url, json=changes, headers=login()).status_code == 422


def test_only_public_requests_are_shown_to_others(client):
    client.post(URL, json=body("Secret"), headers=login(1))
    client.post(URL, json=body("Shared", "public"), headers=login(1))
    [seen] = client.get(f"{URL}/public", headers=login(2)).json()
    assert (seen["text"], seen["name"], seen["mine"]) == ("Shared", "User 1", False)
    assert "user_id" not in seen


def test_hidden_name_is_never_sent(client):
    client.post(URL, json=body("Shared", "public", anonymous=True), headers=login(1))
    response = client.get(f"{URL}/public", headers=login(2))
    assert response.json()[0]["name"] is None
    assert "User 1" not in response.text


def test_description(client):
    new = body("Surgery", "public") | {"description": "  On Friday.\n\nFor the doctors.  "}
    added = client.post(URL, json=new, headers=login()).json()
    assert added["description"] == "On Friday.\n\nFor the doctors."
    [seen] = client.get(f"{URL}/public", headers=login(2)).json()
    assert seen["description"] == added["description"]

    # Pages opened before descriptions existed don't send one, and must not erase it.
    url = f"{URL}/{added['id']}"
    kept = client.put(url, json=body("Surgery today", "public"), headers=login()).json()
    assert kept["description"] == added["description"]
    cleared = client.put(url, json=new | {"description": ""}, headers=login()).json()
    assert cleared["description"] == ""


def test_description_is_optional_and_limited(client):
    assert client.post(URL, json=body("Hi"), headers=login()).json()["description"] == ""
    for bad in ["x" * 3001, "zero\0", 5]:
        new = body("Hi") | {"description": bad}
        assert client.post(URL, json=new, headers=login()).status_code == 422


def test_users_cannot_change_each_others_requests(client):
    mine = client.post(URL, json=body("Mine", "public"), headers=login(1))
    url = f"{URL}/{mine.json()['id']}"
    assert client.put(url, json=body("Hacked"), headers=login(2)).status_code == 404
    assert client.delete(url, headers=login(2)).status_code == 404
    assert client.get(URL, headers=login(1)).json()[0]["text"] == "Mine"


def test_rejects_unknown_visibility_and_huge_ids(client):
    assert client.post(URL, json=body("Hi", "groups"), headers=login()).status_code == 422
    assert client.delete(f"{URL}/{2**70}", headers=login()).status_code == 422


@pytest.mark.parametrize("text", ["", "   ", "x" * 1001, "zero\0", None])
def test_rejects_bad_text(client, text):
    assert client.post(URL, json=body(text), headers=login()).status_code == 422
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
        # Four each for 15 people, because of the limit on public requests.
        headers = login(number % 15 + 1)
        return client.post(URL, json=body(str(number), "public"), headers=headers).status_code

    with ThreadPoolExecutor(60) as pool:
        assert set(pool.map(save, range(60))) == {201}
    assert len(client.get(f"{URL}/public", headers=login()).json()) == 60
