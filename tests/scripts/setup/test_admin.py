"""scripts/setup/admin.py: make an account an admin, or take it away."""

from __future__ import annotations

import pytest
from sqlalchemy.orm import Session

from backend.src.db import queries
from scripts.setup.admin import main


def test_makes_and_unmakes_an_admin(db: Session, capsys: pytest.CaptureFixture[str]) -> None:
    queries.add_user(db, "me@example.com", "hash")
    db.commit()
    assert main(["Me@Example.com"], sessions=lambda: db) == 0
    assert is_admin(db) and "now an admin" in capsys.readouterr().out
    assert main(["me@example.com", "--remove"], sessions=lambda: db) == 0
    assert not is_admin(db)


def is_admin(db: Session) -> bool:
    user = queries.user_by_email(db, "me@example.com")
    return user is not None and user.is_admin


def test_an_unknown_email_fails(db: Session, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["nobody@example.com"], sessions=lambda: db) == 1
    assert "Sign up first" in capsys.readouterr().out
