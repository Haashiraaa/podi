"""Dependencies shared by the routes: who is asking."""

from __future__ import annotations

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from backend.src.api.session import CLIENT_HEADER, CLIENT_VALUE, COOKIE_NAME, SAFE_METHODS
from backend.src.db.orm.tables import User
from backend.src.db.session import get_db
from backend.src.schemas import AccessClaims
from backend.src.security.tokens import decode_access_token

_bearer = HTTPBearer(auto_error=False)

UNAUTHORIZED = HTTPException(
    status.HTTP_401_UNAUTHORIZED, "Not signed in", headers={"WWW-Authenticate": "Bearer"}
)


def request_token(request: Request, creds: HTTPAuthorizationCredentials | None) -> str:
    """The bearer token, or else the cookie. A cookie login that changes something must
    prove it came from our own web app (see api/session.py)."""
    if creds is not None:
        return creds.credentials
    token = request.cookies.get(COOKIE_NAME)
    if token is None:
        raise UNAUTHORIZED
    if request.method not in SAFE_METHODS and request.headers.get(CLIENT_HEADER) != CLIENT_VALUE:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Missing client header")
    return token


def get_current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    claims = decode_access_token(request_token(request, creds))
    user = db.get(User, claims.user_id) if claims else None
    if claims is None or user is None or not user.is_active or issued_before_password(claims, user):
        raise UNAUTHORIZED
    return user


def issued_before_password(claims: AccessClaims, user: User) -> bool:
    """A password change (reset) signs out every login made before it."""
    changed = user.password_changed_at
    return changed is not None and claims.issued_at < int(changed.timestamp())


def require_admin(user: User = Depends(get_current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admins only")
    return user
