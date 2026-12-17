"""scripts/test/api.py against the app itself, through the test client."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from scripts.test import api


def test_every_check_passes_with_a_throwaway_account(client: TestClient, capsys: pytest.CaptureFixture[str]) -> None:
    assert api.run(api.Api(client.request)) == 0
    assert "all checks passed" in capsys.readouterr().out


def test_an_existing_account_logs_in(client: TestClient) -> None:
    client.post("/api/auth/register", json={"email": "me@example.com", "password": "correct horse"})
    assert api.run(api.Api(client.request), "me@example.com", "correct horse") == 0


def test_a_wrong_password_fails(client: TestClient, capsys: pytest.CaptureFixture[str]) -> None:
    assert api.run(api.Api(client.request), "me@example.com", "wrong horse") == 1
    assert "FAIL log in" in capsys.readouterr().out


def test_no_server_ends_with_a_hint() -> None:
    with pytest.raises(SystemExit, match="Start the API first"):
        api.main(["--url", "http://127.0.0.1:9"])
