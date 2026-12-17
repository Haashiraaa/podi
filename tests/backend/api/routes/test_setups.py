"""Setups through the API: only your own, checked plug-ins, and no secrets in or out."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.src.db import queries
from backend.src.schemas import PluginChoice, ScanConfig
from tests.backend.db.test_queries import signal

CONSOLE = {"notifier": {"name": "console"}}


def sign_up(client: TestClient, email: str) -> dict[str, str]:
    body = {"email": email, "password": "correct horse"}
    token = client.post("/api/auth/register", json=body).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def me(client: TestClient) -> dict[str, str]:
    return sign_up(client, "me@example.com")


def create(client: TestClient, auth: dict[str, str], name: str = "main", config: dict[str, Any] = CONSOLE) -> Any:  # noqa: ANN401
    return client.post("/api/setups", json={"name": name, "config": config}, headers=auth)


def test_create_list_edit_delete(client: TestClient, me: dict[str, str]) -> None:
    made = create(client, me).json()
    assert made["config"]["notifier"]["name"] == "console" and made["enabled"]
    edited = client.patch(f"/api/setups/{made['id']}", json={"enabled": False, "name": "quiet"}, headers=me)
    assert (edited.json()["name"], edited.json()["enabled"]) == ("quiet", False)
    assert [s["name"] for s in client.get("/api/setups", headers=me).json()] == ["quiet"]
    assert client.delete(f"/api/setups/{made['id']}", headers=me).status_code == 204
    assert client.get("/api/setups", headers=me).json() == []


def test_names_are_unique_per_person(client: TestClient, me: dict[str, str]) -> None:
    create(client, me)
    assert create(client, me).status_code == 409
    assert create(client, sign_up(client, "you@example.com")).status_code == 201
    other = create(client, me, "other").json()
    assert client.patch(f"/api/setups/{other['id']}", json={"name": "main"}, headers=me).status_code == 409


def test_someone_elses_setup_is_not_found(client: TestClient, me: dict[str, str]) -> None:
    mine = create(client, me).json()
    you = sign_up(client, "you@example.com")
    for method in ("get", "delete"):
        assert getattr(client, method)(f"/api/setups/{mine['id']}", headers=you).status_code == 404
    assert client.get(f"/api/setups/{mine['id']}/signals", headers=you).status_code == 404


def test_unknown_plugins_and_bad_settings_are_refused(client: TestClient, me: dict[str, str]) -> None:
    unknown = create(client, me, config={"strategy": {"name": "nope"}, **CONSOLE})
    assert unknown.status_code == 422 and "nope" in unknown.json()["detail"]
    bad = create(client, me, config={"strategy": {"name": "momentum_v4", "settings": {"sma_len": 1}}, **CONSOLE})
    assert bad.status_code == 422


def test_bot_tokens_are_refused(client: TestClient, me: dict[str, str]) -> None:
    telegram = {"notifier": {"name": "telegram", "settings": {"bot_token": "123:abc", "chat_id": "1"}}}
    response = create(client, me, config=telegram)
    assert response.status_code == 422 and "bot_token" in response.json()["detail"]


def test_a_stored_bot_token_is_never_shown(client: TestClient, me: dict[str, str], db: Session) -> None:
    user = queries.user_by_email(db, "me@example.com")
    assert user is not None
    settings = {"bot_token": "123:abc", "chat_id": "1"}
    queries.add_setup(db, user.id, "cli", ScanConfig(notifier=PluginChoice(name="telegram", settings=settings)))
    db.commit()
    shown = client.get("/api/setups", headers=me).json()[0]["config"]["notifier"]["settings"]
    assert shown == {"chat_id": "1"}


def test_signals_of_a_setup(client: TestClient, me: dict[str, str], db: Session) -> None:
    made = create(client, me).json()
    found = signal()
    queries.save_signal(db, made["id"], found, sent=True)
    db.commit()
    rows = client.get(f"/api/setups/{made['id']}/signals", headers=me).json()
    assert [r["symbol"] for r in rows] == [found.symbol] and rows[0]["sent_at"]


def test_plugins_are_listed_with_their_settings(client: TestClient, me: dict[str, str]) -> None:
    kinds = client.get("/api/plugins", headers=me).json()
    names = {kind: [p["name"] for p in plugins] for kind, plugins in kinds.items()}
    assert "momentum_v4" in names["strategy"] and "telegram" in names["notifier"]
    client.cookies.clear()  # signing up also set the login cookie
    assert client.get("/api/plugins").status_code == 401


def test_setups_need_a_login(client: TestClient) -> None:
    assert client.get("/api/setups").status_code == 401
