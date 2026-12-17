"""Notifier channels: secrets go in encrypted, never come out, and setups can send to them."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.src.db.orm.tables import NotifierChannel
from backend.src.notifiers.console import Console
from backend.src.notifiers.telegram import Telegram

TELEGRAM = {"name": "my bot", "kind": "telegram", "settings": {"bot_token": "123:secret", "chat_id": "42"}}


def sign_up(client: TestClient, email: str) -> dict[str, str]:
    body = {"email": email, "password": "correct horse"}
    token = client.post("/api/auth/register", json=body).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def me(client: TestClient) -> dict[str, str]:
    return sign_up(client, "me@example.com")


def make(client: TestClient, auth: dict[str, str], body: dict[str, Any] = TELEGRAM) -> Any:  # noqa: ANN401
    return client.post("/api/channels", json=body, headers=auth)


def test_the_token_is_stored_encrypted_and_never_shown(client: TestClient, me: dict[str, str], db: Session) -> None:
    made = make(client, me)
    assert made.status_code == 201
    shown = made.json()
    assert shown["settings"]["chat_id"] == "42" and "bot_token" not in shown["settings"]
    assert shown["secrets_set"] == ["bot_token"]
    row = db.get_one(NotifierChannel, shown["id"])
    assert "123:secret" not in row.secrets and "123:secret" not in str(row.settings)
    assert "123:secret" not in client.get("/api/channels", headers=me).text


def test_editing_without_the_token_keeps_it(client: TestClient, me: dict[str, str], monkeypatch: pytest.MonkeyPatch) -> None:
    made = make(client, me).json()
    edited = client.patch(f"/api/channels/{made['id']}", json={"settings": {"chat_id": "7"}}, headers=me)
    assert edited.json()["settings"]["chat_id"] == "7" and edited.json()["secrets_set"] == ["bot_token"]
    sent: list[str] = []
    monkeypatch.setattr(Telegram, "send", lambda self, text: sent.append(self.url()) or True)
    assert client.post(f"/api/channels/{made['id']}/test", headers=me).json() == {"sent": True}
    assert "123:secret" in sent[0]  # the stored token is used


def test_bad_kinds_and_settings_are_refused(client: TestClient, me: dict[str, str]) -> None:
    assert make(client, me, {**TELEGRAM, "kind": "pigeon"}).status_code == 422
    assert make(client, me, {**TELEGRAM, "settings": {"nope": 1}}).status_code == 422


def test_names_are_unique_and_others_channels_are_hidden(client: TestClient, me: dict[str, str]) -> None:
    made = make(client, me).json()
    assert make(client, me).status_code == 409
    you = sign_up(client, "you@example.com")
    assert client.get(f"/api/channels/{made['id']}", headers=you).status_code == 404
    setup = {"name": "s", "channel_id": made["id"], "config": {"notifier": {"name": "console"}}}
    assert client.post("/api/setups", json=setup, headers=you).status_code == 422


def test_a_channel_in_use_cannot_be_deleted(client: TestClient, me: dict[str, str]) -> None:
    made = make(client, me).json()
    setup = {"name": "main", "channel_id": made["id"], "config": {"notifier": {"name": "console"}}}
    created = client.post("/api/setups", json=setup, headers=me).json()
    assert created["channel_id"] == made["id"]
    refused = client.delete(f"/api/channels/{made['id']}", headers=me)
    assert refused.status_code == 409 and "main" in refused.json()["detail"]
    client.patch(f"/api/setups/{created['id']}", json={"channel_id": 0}, headers=me)
    assert client.delete(f"/api/channels/{made['id']}", headers=me).status_code == 204


def test_a_console_channel_needs_no_secrets(client: TestClient, me: dict[str, str], monkeypatch: pytest.MonkeyPatch) -> None:
    made = make(client, me, {"name": "screen", "kind": "console"}).json()
    assert made["secrets_set"] == []
    monkeypatch.setattr(Console, "send", lambda self, text: True)
    assert client.post(f"/api/channels/{made['id']}/test", headers=me).json() == {"sent": True}
