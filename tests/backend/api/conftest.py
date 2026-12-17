"""The `client` fixture lives in tests/conftest.py (scripts/test uses it too)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def web(client: TestClient) -> TestClient:
    """The same client, sending the web app's header."""
    client.headers["X-Podi-Client"] = "web"
    return client
