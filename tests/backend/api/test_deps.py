"""A cookie login can read freely but needs the web app's header to change anything."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.src.api.deps import get_current_user, require_admin
from backend.src.api.session import CLIENT_HEADER, COOKIE_NAME
from backend.src.db import queries
from backend.src.db.orm.tables import User
from backend.src.db.session import get_db
from backend.src.security.tokens import create_access_token


@pytest.fixture
def tiny(db: Session) -> Iterator[TestClient]:
    app = FastAPI()

    @app.post("/change")
    def change(user: User = Depends(get_current_user)) -> int:
        return user.id

    @app.get("/admin")
    def admin(user: User = Depends(require_admin)) -> int:
        return user.id

    def same_session() -> Iterator[Session]:
        yield db

    app.dependency_overrides[get_db] = same_session
    yield TestClient(app)


def signed_in(db: Session, client: TestClient, is_admin: bool = False) -> None:
    user = queries.add_user(db, "me@example.com", "!", is_admin=is_admin)
    db.commit()
    client.cookies.set(COOKIE_NAME, create_access_token(user.id))


def test_a_cookie_change_without_the_header_is_refused(db: Session, tiny: TestClient) -> None:
    signed_in(db, tiny)
    assert tiny.post("/change").status_code == 403
    assert tiny.post("/change", headers={CLIENT_HEADER: "web"}).status_code == 200


def test_admin_routes_refuse_other_users(db: Session, tiny: TestClient) -> None:
    signed_in(db, tiny)
    assert tiny.get("/admin").status_code == 403


def test_admin_routes_let_admins_in(db: Session, tiny: TestClient) -> None:
    signed_in(db, tiny, is_admin=True)
    assert tiny.get("/admin").status_code == 200
