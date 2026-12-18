"""The emails an account gets: confirm your address, and reset your password.

Each function opens its own database session from `sessions`, so a route can hand it to a
background task and answer at once. Answering at once is what keeps "forgot password" from
revealing which addresses have an account: the answer takes as long either way.
"""

from __future__ import annotations

from collections.abc import Callable

from sqlalchemy.orm import Session

from backend.src.db import queries
from backend.src.db.orm.tables import User
from backend.src.exceptions.errors import MailError
from backend.src.logger import logger
from backend.src.mail.sender import link_for, require_mail_config, send_mail
from backend.src.schemas import TokenPurpose
from backend.src.security import mail_tokens

Sessions = Callable[[], Session]


def verification_text(link: str) -> tuple[str, str]:
    body = (
        "Hi,\n\n"
        "Confirm this email address for your podi account by opening the link below. "
        "It works for 48 hours.\n\n"
        f"{link}\n\n"
        "If you didn't create a podi account, you can ignore this email.\n\n"
        "podi"
    )
    return "Confirm your email for podi", body


def reset_text(link: str) -> tuple[str, str]:
    body = (
        "Hi,\n\n"
        "Someone asked to reset the password for your podi account. To choose a new "
        "password, open the link below. It works once, for 1 hour.\n\n"
        f"{link}\n\n"
        "If this wasn't you, ignore this email: your password stays the same.\n\n"
        "podi"
    )
    return "Reset your podi password", body


WORDING: dict[TokenPurpose, Callable[[str], tuple[str, str]]] = {
    TokenPurpose.EMAIL_VERIFY: verification_text,
    TokenPurpose.PASSWORD_RESET: reset_text,
}


def deliver(sessions: Sessions, user_id: int, purpose: TokenPurpose) -> None:
    """Issue a fresh link for this user and email it. Raises MailError when it cannot."""
    config = require_mail_config()
    with sessions() as db:
        user = db.get(User, user_id)
        if user is None:
            return
        token = mail_tokens.issue(db, user, purpose)
        subject, body = WORDING[purpose](link_for(config, purpose, token))
        send_mail(user.email, subject, body)


def send_verification(sessions: Sessions, user_id: int) -> None:
    """Email a confirm-your-address link. Raises MailError when it cannot."""
    deliver(sessions, user_id, TokenPurpose.EMAIL_VERIFY)


def send_verification_quietly(sessions: Sessions, user_id: int) -> None:
    """The same, for a background task: a failure is logged, never raised."""
    try:
        send_verification(sessions, user_id)
    except MailError as exc:
        logger.warning(f"verification email not sent user={user_id}: {exc}")


def send_password_reset(sessions: Sessions, email: str) -> None:
    """Email a reset link if this address has an account. Never raises, and never says
    whether the account exists."""
    try:
        with sessions() as db:
            user = queries.user_by_email(db, email)
            user_id = user.id if user is not None and user.is_active else None
        if user_id is not None:
            deliver(sessions, user_id, TokenPurpose.PASSWORD_RESET)
    except MailError as exc:
        logger.warning(f"password reset email not sent: {exc}")
