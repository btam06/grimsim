import pytest

from app.config import settings
from app.services.accounts import Accounts, hash_password, verify


@pytest.fixture
def auth_dir(tmp_path, monkeypatch):
    # The owner's login, made by hand on the server (htpasswd -B), before
    # there's an admins file.
    (tmp_path / "htpasswd").write_text(f"owner:{hash_password('owner-pass')}\n")
    monkeypatch.setattr(settings, "auth_dir", str(tmp_path))
    return tmp_path


def as_(name):
    return {"X-Remote-User": name}


def logins(folder):
    return dict(line.split(":", 1) for line in (folder / "htpasswd").read_text().splitlines())


def test_hashes_are_htpasswds_bcrypt():
    hashed = hash_password("a password")
    assert hashed.startswith("$2y$")
    assert verify("a password", hashed)
    assert not verify("another one", hashed)


async def test_without_an_auth_dir_there_is_nothing_to_manage(client, monkeypatch):
    monkeypatch.setattr(settings, "auth_dir", None)
    assert (await client.get("/accounts/me", headers=as_("owner"))).json() == {
        "enabled": False,
        "name": None,
        "admin": False,
    }
    assert (await client.get("/accounts", headers=as_("owner"))).status_code == 404


async def test_the_logins_there_first_are_admins(client, auth_dir):
    me = (await client.get("/accounts/me", headers=as_("owner"))).json()
    assert me == {"enabled": True, "name": "owner", "admin": True}
    assert (auth_dir / "admins").read_text() == "owner\n"


async def test_an_admin_adds_a_login_nginx_can_check(client, auth_dir):
    response = await client.post(
        "/accounts", headers=as_("owner"), json={"name": "friend", "password": "friend-pass"}
    )
    assert response.status_code == 201
    assert verify("friend-pass", logins(auth_dir)["friend"])
    assert {"name": "friend", "admin": False} in (
        await client.get("/accounts", headers=as_("owner"))
    ).json()
    # (nginx's workers read it as another user.)
    assert (auth_dir / "htpasswd").stat().st_mode & 0o044 == 0o044


async def test_names_and_passwords_are_checked(client, auth_dir):
    for payload in (
        {"name": "has:colon", "password": "long enough"},
        {"name": "", "password": "long enough"},
        {"name": "friend", "password": "short"},
        {"name": "owner", "password": "long enough"},
    ):
        response = await client.post("/accounts", headers=as_("owner"), json=payload)
        assert response.status_code == 400, payload


async def test_only_admins_manage_logins(client, auth_dir):
    await client.post(
        "/accounts", headers=as_("owner"), json={"name": "friend", "password": "friend-pass"}
    )
    assert (await client.get("/accounts", headers=as_("friend"))).status_code == 403
    response = await client.post(
        "/accounts", headers=as_("friend"), json={"name": "other", "password": "other-pass"}
    )
    assert response.status_code == 403
    assert (await client.delete("/accounts/owner", headers=as_("friend"))).status_code == 403
    # ... but everyone changes their own password.
    response = await client.put(
        "/accounts/me/password", headers=as_("friend"), json={"password": "new-friend-pass"}
    )
    assert response.status_code == 204
    assert verify("new-friend-pass", logins(auth_dir)["friend"])


async def test_no_login_no_account(client, auth_dir):
    assert (await client.get("/accounts/me")).json()["enabled"] is False
    assert (await client.get("/accounts")).status_code == 403
    assert (await client.get("/accounts", headers=as_("stranger"))).status_code == 403


async def test_admins_are_made_and_unmade(client, auth_dir):
    await client.post(
        "/accounts",
        headers=as_("owner"),
        json={"name": "friend", "password": "friend-pass", "admin": True},
    )
    assert (await client.get("/accounts/me", headers=as_("friend"))).json()["admin"] is True
    response = await client.put("/accounts/friend/admin", headers=as_("owner"), json={"admin": False})
    assert response.json() == {"name": "friend", "admin": False}
    assert (await client.get("/accounts", headers=as_("friend"))).status_code == 403


async def test_you_cant_lock_yourself_out(client, auth_dir):
    response = await client.put("/accounts/owner/admin", headers=as_("owner"), json={"admin": False})
    assert response.status_code == 400
    assert (await client.delete("/accounts/owner", headers=as_("owner"))).status_code == 400
    assert "owner" in logins(auth_dir)


async def test_an_admin_sets_a_password_and_removes_a_login(client, auth_dir):
    await client.post(
        "/accounts", headers=as_("owner"), json={"name": "friend", "password": "friend-pass"}
    )
    response = await client.put(
        "/accounts/friend/password", headers=as_("owner"), json={"password": "reset-pass"}
    )
    assert response.status_code == 204
    assert verify("reset-pass", logins(auth_dir)["friend"])
    assert (await client.delete("/accounts/friend", headers=as_("owner"))).status_code == 204
    assert "friend" not in logins(auth_dir)
    assert (await client.delete("/accounts/friend", headers=as_("owner"))).status_code == 404


def test_comments_and_hand_made_logins_are_read(tmp_path):
    (tmp_path / "htpasswd").write_text(
        f"# made by hand\nowner:{hash_password('owner-pass')}\n\n"
    )
    (tmp_path / "admins").write_text("owner\n")
    assert Accounts(tmp_path).list() == [{"name": "owner", "admin": True}]
