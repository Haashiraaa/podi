"""A test client whose requests use the test's own database session."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.src.db.session import get_db
from backend.src.main import app


@pytest.fixture
def client(db: Session) -> Iterator[TestClient]:
    def same_session() -> Iterator[Session]:
        yield db

    app.dependency_overrides[get_db] = same_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def web(client: TestClient) -> TestClient:
    """The same client, sending the web app's header."""
    client.headers["X-Podi-Client"] = "web"
    return client
