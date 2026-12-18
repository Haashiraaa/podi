"""Admin routes and per-user limits on setups and channels."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.src.api.routes.admin import NOT_YOURSELF
from backend.src.db import queries
from backend.src.db.orm.tables import User
from tests.backend.api.routes.test_setups import create, sign_up

Auth = dict[str, str]
CONSOLE_CHANNEL = {"name": "here", "kind": "console", "settings": {}}


def user(db: Session, email: str) -> User:
    found = queries.user_by_email(db, email)
    assert found is not None
    return found


@pytest.fixture
def admin(client: TestClient, db: Session) -> Auth:
    auth = sign_up(client, "boss@example.com")
    user(db, "boss@example.com").is_admin = True
    db.commit()
    return auth


@pytest.fixture
def me(client: TestClient) -> Auth:
    return sign_up(client, "me@example.com")


def my_id(db: Session) -> int:
    return user(db, "me@example.com").id


def channel(client: TestClient, auth: Auth, name: str) -> int:
    return client.post("/api/channels", json={**CONSOLE_CHANNEL, "name": name}, headers=auth).status_code


# --------------------------------------------------------------------------------------
# Limits
# --------------------------------------------------------------------------------------
def test_the_default_limit_stops_a_fourth_setup(client: TestClient, me: Auth) -> None:
    codes = [create(client, me, name=f"s{i}").status_code for i in range(4)]
    assert codes == [201, 201, 201, 403]
    assert "limit of 3 setups" in create(client, me, name="s9").json()["detail"]


def test_the_default_limit_stops_a_fourth_channel(client: TestClient, me: Auth) -> None:
    assert [channel(client, me, f"c{i}") for i in range(4)] == [201, 201, 201, 403]


def test_my_limits_show_what_i_use(client: TestClient, me: Auth) -> None:
    create(client, me)
    limits = client.get("/api/auth/limits", headers=me).json()
    assert limits == {"setups": {"used": 1, "limit": 3}, "channels": {"used": 0, "limit": 3}}


def test_admins_have_no_limit(client: TestClient, admin: Auth) -> None:
    assert all(create(client, admin, name=f"s{i}").status_code == 201 for i in range(5))
    assert client.get("/api/auth/limits", headers=admin).json()["setups"] == {"used": 5, "limit": None}


# --------------------------------------------------------------------------------------
# Admin routes
# --------------------------------------------------------------------------------------
def test_admin_routes_are_for_admins_only(client: TestClient, me: Auth) -> None:
    assert client.get("/api/admin/users", headers=me).status_code == 403
    client.cookies.clear()  # sign-up left a login cookie
    assert client.get("/api/admin/users").status_code == 401


def test_an_admin_sees_every_user_with_their_usage(client: TestClient, admin: Auth, me: Auth) -> None:
    create(client, me)
    users = client.get("/api/admin/users", headers=admin).json()
    assert [u["email"] for u in users] == ["boss@example.com", "me@example.com"]
    assert users[1]["limits"]["setups"] == {"used": 1, "limit": 3} and users[1]["max_setups"] is None


def test_an_admin_raises_a_limit_and_null_goes_back_to_the_default(client: TestClient, db: Session,
                                                                   admin: Auth, me: Auth) -> None:
    url = f"/api/admin/users/{my_id(db)}"
    raised = client.patch(url, json={"max_setups": 5}, headers=admin).json()
    assert raised["limits"]["setups"]["limit"] == 5
    assert all(create(client, me, name=f"s{i}").status_code == 201 for i in range(5))
    back = client.patch(url, json={"max_setups": None}, headers=admin).json()
    assert back["max_setups"] is None and back["limits"]["setups"] == {"used": 5, "limit": 3}
    assert create(client, me, name="more").status_code == 403  # keeps the 5, can't add


def test_a_switched_off_account_is_signed_out(client: TestClient, db: Session, admin: Auth, me: Auth) -> None:
    url = f"/api/admin/users/{my_id(db)}"
    assert client.patch(url, json={"is_active": False}, headers=admin).json()["is_active"] is False
    assert client.get("/api/auth/me", headers=me).status_code == 401
    login = client.post("/api/auth/login", json={"email": "me@example.com", "password": "correct horse"})
    assert login.status_code == 400
    assert client.patch(url, json={"is_active": True}, headers=admin).status_code == 200
    assert client.get("/api/auth/me", headers=me).status_code == 200


def test_an_admin_cannot_switch_off_or_demote_themselves(client: TestClient, db: Session, admin: Auth) -> None:
    url = f"/api/admin/users/{user(db, 'boss@example.com').id}"
    for change in ({"is_active": False}, {"is_admin": False}):
        response = client.patch(url, json=change, headers=admin)
        assert response.status_code == 400 and response.json()["detail"] == NOT_YOURSELF


def test_unknown_users_and_fields(client: TestClient, db: Session, admin: Auth, me: Auth) -> None:
    assert client.get("/api/admin/users/999999", headers=admin).status_code == 404
    url = f"/api/admin/users/{my_id(db)}"
    assert client.patch(url, json={"email": "x@example.com"}, headers=admin).status_code == 422
    assert client.patch(url, json={"max_setups": -1}, headers=admin).status_code == 422
