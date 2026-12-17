"""Sign up, log in, log out and /me, with a bearer token and with the cookie."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.src.api.routes.auth import EMAIL_MAYBE_TAKEN
from backend.src.api.session import COOKIE_NAME
from backend.src.db import queries

ME = {"email": "Me@Example.com", "password": "correct horse"}


def register(client: TestClient, body: dict[str, str] = ME) -> str:
    response = client.post("/api/auth/register", json=body)
    assert response.status_code == 201, response.text
    return response.json()["access_token"]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_register_stores_a_hashed_password_and_a_lower_case_email(client: TestClient, db: Session) -> None:
    token = register(client)
    user = queries.user_by_email(db, "me@example.com")
    assert user is not None and user.password_hash.startswith("$argon2")
    assert client.get("/api/auth/me", headers=bearer(token)).json()["email"] == "me@example.com"


def test_register_refuses_a_taken_email_without_saying_so(client: TestClient) -> None:
    register(client)
    response = client.post("/api/auth/register", json={**ME, "email": "me@example.com"})
    assert response.status_code == 409 and response.json()["detail"] == EMAIL_MAYBE_TAKEN


def test_register_checks_the_email_and_password(client: TestClient) -> None:
    assert client.post("/api/auth/register", json={**ME, "email": "nope"}).status_code == 422
    assert client.post("/api/auth/register", json={**ME, "password": "short"}).status_code == 422


def test_login_with_the_right_password_only(client: TestClient) -> None:
    register(client)
    assert client.post("/api/auth/login", json=ME).status_code == 200
    wrong = client.post("/api/auth/login", json={**ME, "password": "wrong horse"})
    unknown = client.post("/api/auth/login", json={**ME, "email": "who@example.com"})
    assert wrong.status_code == unknown.status_code == 400
    assert wrong.json() == unknown.json()


def test_the_web_app_gets_a_cookie_and_no_token(web: TestClient) -> None:
    response = web.post("/api/auth/register", json=ME)
    assert response.json()["access_token"] == ""
    assert COOKIE_NAME in response.cookies
    assert web.get("/api/auth/me").status_code == 200


def test_logout_clears_the_cookie(web: TestClient) -> None:
    web.post("/api/auth/register", json=ME)
    web.post("/api/auth/logout")
    assert web.get("/api/auth/me").status_code == 401


def test_me_refuses_bad_and_missing_tokens(client: TestClient) -> None:
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers=bearer("not.a.token")).status_code == 401


def test_a_disabled_account_cannot_sign_in(client: TestClient, db: Session) -> None:
    token = register(client)
    user = queries.user_by_email(db, "me@example.com")
    assert user is not None
    user.is_active = False
    db.commit()
    assert client.get("/api/auth/me", headers=bearer(token)).status_code == 401
    assert client.post("/api/auth/login", json=ME).status_code == 400


def test_health(client: TestClient) -> None:
    assert client.get("/api/health").json()["status"] == "ok"


def test_wrong_passwords_are_limited_per_account(client: TestClient) -> None:
    register(client)
    wrong = {**ME, "password": "wrong horse"}
    for _ in range(5):
        assert client.post("/api/auth/login", json=wrong).status_code == 400
    blocked = client.post("/api/auth/login", json=ME)  # even the right one, for a while
    assert blocked.status_code == 429 and int(blocked.headers["Retry-After"]) > 0
    assert client.post("/api/auth/login", json={**ME, "email": "other@example.com"}).status_code == 400


def test_sign_ups_are_limited_per_address(client: TestClient) -> None:
    for n in range(5):
        register(client, {**ME, "email": f"me{n}@example.com"})
    assert client.post("/api/auth/register", json={**ME, "email": "me9@example.com"}).status_code == 429
