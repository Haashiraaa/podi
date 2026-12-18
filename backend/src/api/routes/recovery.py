"""Emailed links: forgot / reset password, and confirm your email address (like Kairon).

Lives under /auth next to the other account routes. The forgot-password answer is the same
whether or not the address has an account, and the email goes out after the answer, so
timing reveals nothing either. Links carry a single-use token (security/mail_tokens.py).
"""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from backend.src.api import limits
from backend.src.api.deps import get_current_user
from backend.src.api.schemas import ForgotPasswordIn, LinkTokenIn, MessageOut, ResetPasswordIn
from backend.src.db.orm.tables import User
from backend.src.db.session import get_db, get_sessions
from backend.src.exceptions.errors import MailError, MailNotConfigured
from backend.src.logger import logger
from backend.src.mail import account
from backend.src.mail.account import Sessions
from backend.src.schemas import TokenPurpose
from backend.src.security import mail_tokens
from backend.src.security.passwords import hash_password
from backend.src.security.ratelimit import RateLimiter, client_ip, get_limiter

router = APIRouter(prefix="/auth", tags=["auth"])

BAD_LINK = "This link has expired or was already used. Ask for a new one."
RESET_SENT = "If that address has an account, we've emailed a link to reset the password."
VERIFY_SENT = "We've sent a confirmation link to your email."


def spend_link(db: Session, limiter: RateLimiter, raw: str, purpose: TokenPurpose, ip: str) -> User:
    """Redeem a token for an active user whose address is still the one it was sent to.
    Any failure counts against the caller's address and gets the same answer."""
    rule = limits.link_failures(ip)
    limiter.check([rule])
    token = mail_tokens.redeem(db, raw, purpose)
    user = db.get(User, token.user_id) if token else None
    if token is None or user is None or not user.is_active or user.email != token.email:
        db.rollback()
        limiter.hit([rule])
        raise HTTPException(status.HTTP_400_BAD_REQUEST, BAD_LINK)
    return user


@router.post("/forgot-password", response_model=MessageOut, status_code=status.HTTP_202_ACCEPTED)
def forgot_password(body: ForgotPasswordIn, request: Request, background: BackgroundTasks,
                    limiter: RateLimiter = Depends(get_limiter),
                    sessions: Sessions = Depends(get_sessions)) -> MessageOut:
    limiter.consume([limits.forgot_password_ip(client_ip(request)), limits.forgot_password_email(body.email)])
    background.add_task(account.send_password_reset, sessions, body.email)
    return MessageOut(message=RESET_SENT)


@router.post("/reset-password", status_code=status.HTTP_204_NO_CONTENT)
def reset_password(body: ResetPasswordIn, request: Request, db: Session = Depends(get_db),
                   limiter: RateLimiter = Depends(get_limiter)) -> None:
    """Sets the new password and signs out every earlier login. Sign in again afterwards."""
    user = spend_link(db, limiter, body.token, TokenPurpose.PASSWORD_RESET, client_ip(request))
    now = datetime.now(UTC)
    user.password_hash = hash_password(body.new_password)
    user.password_changed_at = now  # every login token issued before now stops working
    if user.email_verified_at is None:
        user.email_verified_at = now  # the link reached this inbox, so the address is theirs
    mail_tokens.discard_unspent(db, user.id, TokenPurpose.PASSWORD_RESET)
    db.commit()
    logger.info(f"password reset user={user.id}")


@router.post("/verify-email", status_code=status.HTTP_204_NO_CONTENT)
def verify_email(body: LinkTokenIn, request: Request, db: Session = Depends(get_db),
                 limiter: RateLimiter = Depends(get_limiter)) -> None:
    """Public on purpose: people open the link on whatever device their email is on."""
    user = spend_link(db, limiter, body.token, TokenPurpose.EMAIL_VERIFY, client_ip(request))
    user.email_verified_at = datetime.now(UTC)
    db.commit()
    logger.info(f"email verified user={user.id}")


@router.post("/send-verification", response_model=MessageOut, status_code=status.HTTP_202_ACCEPTED)
def send_verification(user: User = Depends(get_current_user), limiter: RateLimiter = Depends(get_limiter),
                      sessions: Sessions = Depends(get_sessions)) -> MessageOut:
    """Sends a new confirmation link now, so the web app can say whether it went out."""
    if user.email_verified_at is not None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Your email is already confirmed.")
    limiter.consume(limits.verification_sends(user.id))
    try:
        account.send_verification(sessions, user.id)
    except MailNotConfigured:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Email isn't set up on this server yet.") from None
    except MailError as exc:
        logger.error(f"verification email failed user={user.id}: {exc}")
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Couldn't send the email. Try again in a moment.") from None
    return MessageOut(message=VERIFY_SENT)
