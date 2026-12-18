"""Accounts: sign up, log in, log out, and who am I.

Sign-up and login hand back a JWT and set it as an HttpOnly cookie (api/session.py). A wrong
password is a 400, not a 401, so the web app can sign people out on any 401 without
confusing the two.
"""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.src.api import limits, quotas
from backend.src.api.deps import get_current_user
from backend.src.api.schemas import LimitsOut, LoginIn, RegisterIn, TokenOut, UserOut
from backend.src.api.session import end_session, start_session
from backend.src.config import get_settings
from backend.src.db import queries
from backend.src.db.orm.tables import User
from backend.src.db.session import get_db, get_sessions
from backend.src.mail import account
from backend.src.mail.account import Sessions
from backend.src.security.passwords import DUMMY_HASH, hash_password, verify_password
from backend.src.security.ratelimit import RateLimiter, client_ip, get_limiter

router = APIRouter(prefix="/auth", tags=["auth"])

# Never confirms to a stranger that an email has an account; points a real owner to sign in.
EMAIL_MAYBE_TAKEN = (
    "We could not create an account with these details. If you already have one, sign in"
)
WRONG_LOGIN = "Wrong email or password"


def signed_in(request: Request, response: Response, user: User) -> TokenOut:
    return TokenOut(access_token=start_session(request, response, user), user=UserOut.model_validate(user))


@router.post("/register", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def register(body: RegisterIn, request: Request, response: Response, background: BackgroundTasks,
             db: Session = Depends(get_db), limiter: RateLimiter = Depends(get_limiter),
             sessions: Sessions = Depends(get_sessions)) -> TokenOut:
    """Creates the account and, when email is set up, sends a confirm-your-address link."""
    limiter.consume([limits.register_attempts(client_ip(request))])
    if queries.user_by_email(db, body.email):
        raise HTTPException(status.HTTP_409_CONFLICT, EMAIL_MAYBE_TAKEN)
    try:
        user = queries.add_user(db, body.email, hash_password(body.password))
        db.commit()
    except IntegrityError:  # another sign-up with the same email won the race
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, EMAIL_MAYBE_TAKEN) from None
    if get_settings().mail_config() is not None:
        background.add_task(account.send_verification_quietly, sessions, user.id)
    return signed_in(request, response, user)


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db),
          limiter: RateLimiter = Depends(get_limiter)) -> TokenOut:
    ip = client_ip(request)
    failures = limits.login_failures(ip, body.email)
    limiter.consume([limits.login_attempts(ip)])
    limiter.check([failures])
    user = queries.user_by_email(db, body.email)
    # checks a dummy hash when there is no such user, so both cases take as long
    right = verify_password(user.password_hash if user else DUMMY_HASH, body.password)
    if user is None or not right or not user.is_active:
        limiter.hit([failures])
        raise HTTPException(status.HTTP_400_BAD_REQUEST, WRONG_LOGIN)
    return signed_in(request, response, user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response) -> None:
    end_session(response)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> User:
    return user


@router.get("/limits", response_model=LimitsOut)
def my_limits(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> LimitsOut:
    """How many setups and channels you have, and the most you may have (null: no limit)."""
    return quotas.limits_of(db, user)
