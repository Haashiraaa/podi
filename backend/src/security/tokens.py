"""Login tokens: JWTs signed with JWT_SECRET."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import jwt

from backend.src.config import get_settings
from backend.src.schemas import AccessClaims

ALGORITHM = "HS256"


def create_access_token(user_id: int, now: datetime | None = None) -> str:
    settings = get_settings()
    issued = now or datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "iat": issued,
        "exp": issued + timedelta(minutes=settings.jwt_expire_minutes),
    }
    return jwt.encode(payload, settings.require_jwt_secret(), algorithm=ALGORITHM)


def decode_access_token(token: str) -> AccessClaims | None:
    """The token's claims, or None when it is forged, expired or malformed."""
    secret = get_settings().require_jwt_secret()
    try:
        payload = jwt.decode(token, secret, algorithms=[ALGORITHM], options={"require": ["exp", "iat", "sub"]})
        return AccessClaims(int(payload["sub"]), int(payload["iat"]))
    except (jwt.PyJWTError, ValueError, TypeError):
        return None
