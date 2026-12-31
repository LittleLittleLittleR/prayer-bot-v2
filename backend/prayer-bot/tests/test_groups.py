"""Tests for groups: who is in one, who may change that, and who sees its requests."""

from concurrent.futures import ThreadPoolExecutor

import pytest

from database import open_db
from test_prayer_requests import URL, body, login

GROUPS = "/api/groups"


def create(client, name="Youth", owner=1) -> dict:
    created = client.post(GROUPS, json={"name": name}, headers=login(owner))
    assert created.status_code == 201
    return created.json()


def open_app(client, user_id, username=None, age=0):
    """What the page does first. It makes the user known to the bot."""
    headers = login(user_id, age, username=username or f"user_{user_id}")
    assert client.get(URL, headers=headers).status_code == 200


def add(client, group_id, user_id, by=1) -> int:
    """Add someone who has opened the app, and return the status."""
    open_app(client, user_id)
    return add_name(client, group_id, f"@user_{user_id}", by).status_code


def add_name(client, group_id, username, by=1):
    url = f"{GROUPS}/{group_id}/members"
    return client.post(url, json={"username": username}, headers=login(by))


def details(client, group_id, user_id):
    return client.get(f"{GROUPS}/{group_id}", headers=login(user_id))


def member_url(client, group_id, user_id, viewer=1) -> str:
    """The address of someone's membership, as a member of the group sees it."""
    members = details(client, group_id, viewer).json()["members"]
    [found] = [m["id"] for m in members if m["name"] == f"User {user_id}"]
    return f"{GROUPS}/{group_id}/members/{found}"


def remove(client, group_id, user_id, by) -> int:
    url = member_url(client, group_id, user_id)
    return client.delete(url, headers=login(by)).status_code


def let_manage(client, group_id, user_id, can_manage=True, by=1) -> int:
    url = member_url(client, group_id, user_id)
    change = {"can_manage": can_manage}
    return client.patch(url, json=change, headers=login(by)).status_code


def make_owner(client, group_id, user_id, by=1) -> int:
    member_id = int(member_url(client, group_id, user_id).split("/")[-1])
    url = f"{GROUPS}/{group_id}/owner"
    return client.put(url, json={"member_id": member_id}, headers=login(by)).status_code


def leave(client, group_id, user_id) -> int:
    url = f"{GROUPS}/{group_id}/members/me"
    return client.delete(url, headers=login(user_id)).status_code


def roles(client, group_id, viewer=1) -> dict[str, str]:
    return {
        m["name"]: "owner" if m["owner"] else "manager" if m["can_manage"] else "member"
        for m in details(client, group_id, viewer).json()["members"]
    }


def share(client, group_ids, user_id=1, anonymous=False, text="Shared"):
    new = body(text, "groups", anonymous) | {"group_ids": group_ids}
    return client.post(URL, json=new, headers=login(user_id))


def seen_in(client, group_id, user_id) -> list[str]:
    listed = client.get(f"{GROUPS}/{group_id}/prayer-requests", headers=login(user_id))
    assert listed.status_code == 200
    return [request["text"] for request in listed.json()]


def test_create_and_add(client):
    group = create(client, "  Youth 🙏 ")
    assert add(client, group["id"], 2) == 204
    assert add(client, group["id"], 2) == 204  # a second time changes nothing
    assert client.get(GROUPS, headers=login(2)).json() == [
        {
            "id": group["id"],
            "name": "Youth 🙏",
            "mine": False,
            "can_manage": False,
            "member_count": 2,
        }
    ]
    assert client.get(GROUPS, headers=login(3)).json() == []
    assert roles(client, group["id"], 2) == {"User 1": "owner", "User 2": "member"}
    assert "user_id" not in details(client, group["id"], 2).text


def test_bad_group_names(client):
    for name in ["", "  ", "x" * 51, "zero\0"]:
        bad = client.post(GROUPS, json={"name": name}, headers=login())
        assert bad.status_code == 422


def test_finds_people_by_their_current_username(client):
    group = create(client)
    assert add_name(client, group["id"], "@nobody").status_code == 404
    assert add_name(client, group["id"], "").status_code == 404

    open_app(client, 2, "Sam", age=60)
    open_app(client, 3, "sam", age=30)  # 2 gave up the name, and 3 took it
    open_app(client, 2, "Sam", age=60)  # 2 still has the old page open
    open_app(client, 4, "Sam", age=45)  # so does 4, who had it in between
    assert add_name(client, group["id"], " @SAM ").status_code == 204
    assert set(roles(client, group["id"])) == {"User 1", "User 3"}


def test_two_people_swap_usernames_at_once(client):
    with ThreadPoolExecutor(8) as pool:
        for turn in range(20):
            names = ("a", "b") if turn % 2 else ("b", "a")
            age = 100 - turn
            opened = [
                pool.submit(open_app, client, user_id, name, age)
                for user_id, name in zip((1, 2), names)
            ]
            for one in opened:
                one.result()
    with open_db() as db:
        rows = db.execute("SELECT username FROM users ORDER BY user_id").fetchall()
    assert [row["username"] for row in rows] == ["a", "b"]


def test_someone_without_a_username_is_never_matched(client):
    group = create(client)
    client.get(URL, headers=login(2))
    for name in ["", "@", "None", "null"]:
        assert add_name(client, group["id"], name).status_code == 404


def test_only_members_see_group_requests(client):
    group, other = create(client), create(client, "Other", owner=3)
    add(client, group["id"], 2)
    assert share(client, [group["id"]]).status_code == 201

    assert seen_in(client, group["id"], 2) == ["Shared"]
    assert seen_in(client, other["id"], 3) == []
    url = f"{GROUPS}/{group['id']}/prayer-requests"
    assert client.get(url, headers=login(3)).status_code == 404
    assert details(client, group["id"], 3).status_code == 404
    assert client.get(f"{URL}/public", headers=login(2)).json() == []


def test_others_do_not_learn_the_name_or_other_groups(client):
    first, second = create(client), create(client, "Surprise party")
    add(client, first["id"], 2)
    mine = share(client, [first["id"], second["id"]], anonymous=True).json()
    assert [group["name"] for group in mine["groups"]] == ["Surprise party", "Youth"]

    url = f"{GROUPS}/{first['id']}/prayer-requests"
    response = client.get(url, headers=login(2))
    assert response.json()[0]["groups"] == []
    assert "Surprise" not in response.text and "User 1" not in response.text


def test_can_only_share_with_own_groups(client):
    mine, other = create(client), create(client, "Other", owner=3)
    assert share(client, []).status_code == 422
    assert share(client, [other["id"]]).status_code == 404
    assert share(client, [mine["id"], other["id"]]).status_code == 404
    assert client.get(URL, headers=login()).json() == []  # nothing half saved


def test_edit_changes_who_can_see_it(client):
    first, second = create(client), create(client, "Second")
    url = f"{URL}/{share(client, [first['id']]).json()['id']}"

    changes = body("Moved", "groups") | {"group_ids": [second["id"]]}
    assert client.put(url, json=changes, headers=login()).status_code == 200
    assert seen_in(client, first["id"], 1) == []
    assert seen_in(client, second["id"], 1) == ["Moved"]

    # Group ids are ignored when the request isn't shared with groups.
    changes = body("Hidden", "only_me") | {"group_ids": [second["id"]]}
    assert client.put(url, json=changes, headers=login()).json()["groups"] == []
    assert seen_in(client, second["id"], 1) == []


def test_only_members_can_pray(client, monkeypatch):
    sent = []
    monkeypatch.setattr("prayers.notify_requester", lambda *args: sent.append(args))
    group = create(client)
    add(client, group["id"], 2)
    url = f"{URL}/{share(client, [group['id']]).json()['id']}/prayers"
    assert client.post(url, headers=login(3)).status_code == 404
    assert client.post(url, headers=login(2)).status_code == 204
    assert sent == [(1, 1, False)]


def test_members_cannot_change_who_is_in(client):
    group = create(client)
    add(client, group["id"], 2)
    add(client, group["id"], 3)
    before = roles(client, group["id"])
    assert add(client, group["id"], 4, by=2) == 403
    assert remove(client, group["id"], 3, by=2) == 403
    assert let_manage(client, group["id"], 2, by=2) == 403
    assert make_owner(client, group["id"], 2, by=2) == 403
    # Someone outside the group can't tell that it exists.
    assert add(client, group["id"], 4, by=4) == 404
    assert remove(client, group["id"], 3, by=4) == 404
    assert let_manage(client, group["id"], 2, by=4) == 404
    assert make_owner(client, group["id"], 2, by=4) == 404
    assert roles(client, group["id"]) == before


def test_owner_lets_someone_manage(client):
    group = create(client)
    for user_id in (2, 3, 4):
        add(client, group["id"], user_id)
    assert let_manage(client, group["id"], 2) == 204
    assert let_manage(client, group["id"], 3) == 204

    assert add(client, group["id"], 5, by=2) == 204
    assert remove(client, group["id"], 4, by=2) == 204
    # Not the owner, nor each other, nor the owner's own choices.
    assert remove(client, group["id"], 1, by=2) == 403
    assert remove(client, group["id"], 3, by=2) == 403
    assert let_manage(client, group["id"], 5, by=2) == 403
    assert make_owner(client, group["id"], 2, by=2) == 403

    assert let_manage(client, group["id"], 2, False) == 204
    assert add(client, group["id"], 4, by=2) == 403
    assert remove(client, group["id"], 3, by=1) == 204


def test_owner_passes_ownership_on(client):
    group = create(client)
    add(client, group["id"], 2)
    add(client, group["id"], 3)
    let_manage(client, group["id"], 3)
    let_manage(client, group["id"], 1)  # changes nothing for the owner
    assert make_owner(client, group["id"], 3) == 204
    assert roles(client, group["id"]) == {
        "User 1": "member",
        "User 2": "member",
        "User 3": "owner",
    }
    assert add(client, group["id"], 4, by=1) == 403
    # Someone who could add people before owning the group can't do so afterwards.
    assert make_owner(client, group["id"], 2, by=3) == 204
    assert roles(client, group["id"])["User 3"] == "member"
    assert remove(client, group["id"], 1, by=2) == 204


def test_earliest_member_takes_over_when_the_owner_leaves(client):
    group = create(client)
    for user_id in (2, 3, 4):
        add(client, group["id"], user_id)
    # 2 comes back later, so 3 has now been there the longest.
    leave(client, group["id"], 2)
    add(client, group["id"], 2)
    assert leave(client, group["id"], 1) == 204
    assert roles(client, group["id"], 3) == {
        "User 3": "owner",
        "User 4": "member",
        "User 2": "member",
    }
    # Someone who isn't the owner changes nothing by leaving.
    assert leave(client, group["id"], 4) == 204
    assert roles(client, group["id"], 3) == {"User 3": "owner", "User 2": "member"}


def test_group_goes_when_the_last_person_leaves(client):
    group = create(client)
    add(client, group["id"], 2)
    share(client, [group["id"]], user_id=2, text="Keep me")
    assert client.delete(f"{GROUPS}/{group['id']}", headers=login()).status_code == 405
    leave(client, group["id"], 1)
    leave(client, group["id"], 2)
    [kept] = client.get(URL, headers=login(2)).json()
    assert (kept["text"], kept["groups"]) == ("Keep me", [])
    with open_db() as db:
        left = db.execute("SELECT count(*) AS n FROM prayer_groups").fetchone()
    assert left["n"] == 0


@pytest.mark.parametrize("how", ["leaves", "is removed"])
def test_someone_who_goes_stops_sharing(client, how):
    group = create(client)
    add(client, group["id"], 2)
    share(client, [group["id"]], user_id=2, text="Mine")
    share(client, [group["id"]], user_id=1, text="Owner's")
    if how == "leaves":
        assert leave(client, group["id"], 2) == 204
    else:
        assert remove(client, group["id"], 2, by=1) == 204
    assert details(client, group["id"], 2).status_code == 404
    assert seen_in(client, group["id"], 1) == ["Owner's"]
    [kept] = client.get(URL, headers=login(2)).json()
    assert (kept["text"], kept["groups"]) == ("Mine", [])


def test_cannot_change_people_of_another_group(client):
    mine, other = create(client), create(client, "Other", owner=3)
    member = details(client, other["id"], 3).json()["members"][0]["id"]
    url = f"{GROUPS}/{mine['id']}"
    change, owner = {"can_manage": True}, {"member_id": member}
    assert client.delete(f"{url}/members/{member}", headers=login()).status_code == 404
    patched = client.patch(f"{url}/members/{member}", json=change, headers=login())
    assert patched.status_code == 404
    assert client.put(f"{url}/owner", json=owner, headers=login()).status_code == 404
    assert roles(client, other["id"], 3) == {"User 3": "owner"}


def test_saving_while_being_removed(client):
    """Both at once must work, and must never leave a request shared afterwards."""
    group = create(client)
    new = client.post(URL, json=body("New"), headers=login(2))
    request_id = new.json()["id"]
    edit = body("Edited", "groups") | {"group_ids": [group["id"]]}
    with ThreadPoolExecutor(2) as pool:
        for _ in range(25):
            add(client, group["id"], 2)
            shared = client.put(f"{URL}/{request_id}", json=edit, headers=login(2))
            assert shared.status_code == 200
            url = member_url(client, group["id"], 2)
            edited = pool.submit(
                client.put, f"{URL}/{request_id}", json=edit, headers=login(2)
            )
            removed = pool.submit(client.delete, url, headers=login())
            assert removed.result().status_code == 204
            assert edited.result().status_code in (200, 404)
            assert seen_in(client, group["id"], 1) == []


def test_everyone_leaving_at_once(client):
    """A group must always have an owner who is in it, or be gone."""
    with ThreadPoolExecutor(4) as pool:
        for _ in range(10):
            group = create(client)
            for user_id in (2, 3, 4):
                add(client, group["id"], user_id)
            left = pool.map(lambda n: leave(client, group["id"], n), (1, 2, 3))
            assert set(left) == {204}
            assert roles(client, group["id"], 4) == {"User 4": "owner"}
            assert leave(client, group["id"], 4) == 204


def test_sign_in_is_needed(client):
    assert client.get(GROUPS).status_code == 401
    assert client.post(f"{GROUPS}/1/members", json={"username": "x"}).status_code == 401
