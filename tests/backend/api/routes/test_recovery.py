"""Forgot / reset password and email verification, through the API. Email is caught by the
outbox fixture; nothing leaves the machine."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import Session

from backend.src.api.routes.recovery import BAD_LINK
from backend.src.db.orm.tables import AuthToken, User
from backend.src.exceptions.errors import MailError
from tests.backend.api.routes.test_auth import ME, bearer, register
from tests.conftest import Outbox

FORGOT = "/api/auth/forgot-password"
RESET = "/api/auth/reset-password"
VERIFY = "/api/auth/verify-email"
SEND_VERIFY = "/api/auth/send-verification"
EMAIL = "me@example.com"
NEW_PASSWORD = "a brand new password"


def reset_token(client: TestClient, outbox: Outbox) -> str:
    assert client.post(FORGOT, json={"email": EMAIL}).status_code == 202
    return outbox.token_in(outbox.to(EMAIL)[-1])


def verify_token(outbox: Outbox) -> str:
    return outbox.token_in(outbox.to(EMAIL)[-1])


# --------------------------------------------------------------------------------------
# Forgot and reset password
# --------------------------------------------------------------------------------------
def test_forgot_password_emails_a_reset_link(client: TestClient, outbox: Outbox) -> None:
    register(client)
    assert client.post(FORGOT, json={"email": "Me@Example.COM"}).status_code == 202
    message = outbox.to(EMAIL)[-1]
    assert "Reset" in str(message["Subject"])
    assert "https://podi.test/reset-password#token=" in str(message.get_content())


def test_the_answer_is_the_same_for_an_unknown_address(client: TestClient, outbox: Outbox) -> None:
    register(client)
    known = client.post(FORGOT, json={"email": EMAIL})
    unknown = client.post(FORGOT, json={"email": "nobody@example.com"})
    assert (known.status_code, known.json()) == (unknown.status_code, unknown.json())
    assert outbox.to("nobody@example.com") == []


def test_forgot_password_answers_the_same_when_email_is_off(client: TestClient) -> None:
    register(client)
    assert client.post(FORGOT, json={"email": EMAIL}).status_code == 202


def test_reset_sets_the_password_and_signs_out_older_logins(client: TestClient, db: Session,
                                                            outbox: Outbox) -> None:
    old_login = register(client)
    token = reset_token(client, outbox)
    assert client.post(RESET, json={"token": token, "new_password": NEW_PASSWORD}).status_code == 204
    # login tokens count whole seconds; move the reset a second past the old login
    db.execute(update(User).values(password_changed_at=datetime.now(UTC) + timedelta(seconds=1)))
    db.commit()
    assert client.get("/api/auth/me", headers=bearer(old_login)).status_code == 401
    assert client.post("/api/auth/login", json=ME).status_code == 400
    login = client.post("/api/auth/login", json={**ME, "password": NEW_PASSWORD})
    assert login.status_code == 200 and login.json()["user"]["email_verified"] is True


def test_a_reset_link_works_once(client: TestClient, outbox: Outbox) -> None:
    register(client)
    token = reset_token(client, outbox)
    body = {"token": token, "new_password": NEW_PASSWORD}
    assert client.post(RESET, json=body).status_code == 204
    again = client.post(RESET, json=body)
    assert again.status_code == 400 and again.json()["detail"] == BAD_LINK


def test_an_expired_reset_link_is_refused(client: TestClient, db: Session, outbox: Outbox) -> None:
    register(client)
    token = reset_token(client, outbox)
    db.execute(update(AuthToken).values(expires_at=datetime.now(UTC) - timedelta(hours=1)))
    db.commit()
    assert client.post(RESET, json={"token": token, "new_password": NEW_PASSWORD}).status_code == 400


def test_a_link_stops_working_if_the_address_changes(client: TestClient, db: Session,
                                                    outbox: Outbox) -> None:
    register(client)
    token = reset_token(client, outbox)
    db.execute(update(User).values(email="other@example.com"))
    db.commit()  # the rate limiter closes the test's session, which drops uncommitted work
    assert client.post(RESET, json={"token": token, "new_password": NEW_PASSWORD}).status_code == 400


def test_wrong_links_are_rate_limited(client: TestClient) -> None:
    for _ in range(10):
        assert client.post(VERIFY, json={"token": "x" * 40}).status_code == 400
    assert client.post(VERIFY, json={"token": "x" * 40}).status_code == 429


def test_reset_emails_to_one_inbox_are_limited(client: TestClient, outbox: Outbox) -> None:
    register(client)
    codes = [client.post(FORGOT, json={"email": EMAIL}).status_code for _ in range(4)]
    resets = [m for m in outbox.to(EMAIL) if "Reset" in str(m["Subject"])]
    assert codes == [202, 202, 202, 429] and len(resets) == 3


# --------------------------------------------------------------------------------------
# Confirm your email
# --------------------------------------------------------------------------------------
def test_sign_up_sends_a_confirmation_link(client: TestClient, outbox: Outbox) -> None:
    register(client)
    message = outbox.to(EMAIL)[-1]
    assert "Confirm" in str(message["Subject"])
    assert "https://podi.test/verify-email#token=" in str(message.get_content())


def test_the_link_confirms_the_address(client: TestClient, outbox: Outbox) -> None:
    login = register(client)
    assert client.get("/api/auth/me", headers=bearer(login)).json()["email_verified"] is False
    assert client.post(VERIFY, json={"token": verify_token(outbox)}).status_code == 204
    assert client.get("/api/auth/me", headers=bearer(login)).json()["email_verified"] is True


def test_sign_up_works_when_email_is_off(client: TestClient) -> None:
    register(client)


def test_send_verification_sends_a_fresh_link(client: TestClient, outbox: Outbox) -> None:
    login = register(client)
    first = verify_token(outbox)
    assert client.post(SEND_VERIFY, headers=bearer(login)).status_code == 202
    assert client.post(VERIFY, json={"token": first}).status_code == 400  # replaced
    assert client.post(VERIFY, json={"token": verify_token(outbox)}).status_code == 204
    assert client.post(SEND_VERIFY, headers=bearer(login)).status_code == 400  # already confirmed


def test_send_verification_once_a_minute(client: TestClient, outbox: Outbox) -> None:
    login = register(client)
    assert client.post(SEND_VERIFY, headers=bearer(login)).status_code == 202
    assert client.post(SEND_VERIFY, headers=bearer(login)).status_code == 429


def test_send_verification_says_when_email_is_off(client: TestClient) -> None:
    login = register(client)
    assert client.post(SEND_VERIFY, headers=bearer(login)).status_code == 503


@pytest.mark.parametrize("error", [MailError("refused"), OSError("network down")])
def test_send_verification_says_when_sending_fails(client: TestClient, outbox: Outbox,
                                                   error: Exception) -> None:
    login = register(client)
    outbox.error = error
    assert client.post(SEND_VERIFY, headers=bearer(login)).status_code == 502


def test_send_verification_needs_a_login(client: TestClient) -> None:
    assert client.post(SEND_VERIFY).status_code == 401
