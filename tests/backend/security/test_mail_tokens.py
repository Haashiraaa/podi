"""Single-use tokens for emailed links."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from backend.src.db import queries
from backend.src.db.orm.tables import AuthToken, User
from backend.src.schemas import TokenPurpose
from backend.src.security import mail_tokens

RESET = TokenPurpose.PASSWORD_RESET


def make_user(db: Session) -> User:
    return queries.add_user(db, "me@example.com", "hash")


def test_only_the_hash_is_stored(db: Session) -> None:
    raw = mail_tokens.issue(db, make_user(db), RESET)
    stored = db.scalars(select(AuthToken.token_hash)).all()
    assert stored == [mail_tokens.token_hash(raw)] and raw not in stored


def test_a_token_works_once_and_only_for_its_purpose(db: Session) -> None:
    raw = mail_tokens.issue(db, make_user(db), RESET)
    assert mail_tokens.redeem(db, raw, TokenPurpose.EMAIL_VERIFY) is None
    assert mail_tokens.redeem(db, raw, RESET) is not None
    assert mail_tokens.redeem(db, raw, RESET) is None


def test_an_expired_token_does_not_work(db: Session) -> None:
    raw = mail_tokens.issue(db, make_user(db), RESET)
    db.execute(update(AuthToken).values(expires_at=datetime.now(UTC) - timedelta(hours=1)))
    assert mail_tokens.redeem(db, raw, RESET) is None


def test_a_new_token_cancels_the_unspent_one(db: Session) -> None:
    user = make_user(db)
    old = mail_tokens.issue(db, user, RESET)
    new = mail_tokens.issue(db, user, RESET)
    assert mail_tokens.redeem(db, old, RESET) is None
    assert mail_tokens.redeem(db, new, RESET) is not None
