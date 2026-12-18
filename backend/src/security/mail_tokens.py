"""The single-use tokens inside emailed links (password reset, email verification), like
Kairon's.

The token is 256 random bits and only its SHA-256 is stored, so a copy of the database
cannot be turned into working links. Spending one is a single UPDATE ... WHERE used_at IS
NULL, so two requests racing with the same link cannot both win.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, update
from sqlalchemy.orm import Session

from backend.src.db.orm.tables import AuthToken, User
from backend.src.schemas import TokenPurpose

LIFETIME = {
    TokenPurpose.PASSWORD_RESET: timedelta(hours=1),
    TokenPurpose.EMAIL_VERIFY: timedelta(hours=48),
}


def token_hash(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def issue(db: Session, user: User, purpose: TokenPurpose) -> str:
    """Make and commit a fresh token, and return it: the only time it exists in the clear.
    Earlier unspent tokens of the same purpose stop working."""
    discard_unspent(db, user.id, purpose)
    raw = secrets.token_urlsafe(32)
    db.add(AuthToken(user_id=user.id, purpose=purpose.value, token_hash=token_hash(raw),
                     email=user.email, expires_at=datetime.now(UTC) + LIFETIME[purpose]))
    db.commit()
    return raw


def redeem(db: Session, raw: str, purpose: TokenPurpose) -> AuthToken | None:
    """Spend a token. Returns its row, or None when it is unknown, for something else,
    expired or already used. Commits nothing: the caller makes its change and commits, so a
    failure after this call leaves the token unspent."""
    return db.scalars(
        update(AuthToken)
        .where(
            AuthToken.token_hash == token_hash(raw),
            AuthToken.purpose == purpose.value,
            AuthToken.used_at.is_(None),
            AuthToken.expires_at > func.now(),
        )
        .values(used_at=func.now())
        .returning(AuthToken)
    ).first()


def discard_unspent(db: Session, user_id: int, purpose: TokenPurpose) -> None:
    """Cancel every unspent token of this purpose (e.g. other reset links, after a reset)."""
    db.execute(
        delete(AuthToken).where(
            AuthToken.user_id == user_id,
            AuthToken.purpose == purpose.value,
            AuthToken.used_at.is_(None),
        )
    )
