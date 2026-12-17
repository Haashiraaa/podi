"""The web app's login lives in an HttpOnly cookie, so no script on the page can read it.

Scripts and tests send the same token as `Authorization: Bearer` instead. A browser sends the
cookie by itself, even on a request another site's page starts, so a cookie login must also
carry `X-Podi-Client: web` on every request that changes something (see api/deps.py). Another
site's page cannot add that header unless CORS allows it, and CORS only allows our own origins.
"""

from __future__ import annotations

from fastapi import Request, Response

from backend.src.config import get_settings
from backend.src.db.orm.tables import User
from backend.src.security.tokens import create_access_token

COOKIE_NAME = "podi_session"
COOKIE_PATH = "/api"  # the cookie only goes to the API
CLIENT_HEADER = "X-Podi-Client"
CLIENT_VALUE = "web"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})  # these never change anything


def is_web_client(request: Request) -> bool:
    return request.headers.get(CLIENT_HEADER) == CLIENT_VALUE


def start_session(request: Request, response: Response, user: User) -> str:
    """Sets the login cookie. Returns the token for the response body: empty for the web
    app, which never needs to see it, the real token for any other client."""
    settings = get_settings()
    token = create_access_token(user.id)
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=settings.jwt_expire_minutes * 60,
        path=COOKIE_PATH,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
    )
    return "" if is_web_client(request) else token


def end_session(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        COOKIE_NAME, path=COOKIE_PATH, httponly=True, secure=settings.cookie_secure, samesite="lax"
    )
