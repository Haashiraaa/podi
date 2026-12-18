"""Every rate limit the API enforces, in one place. Change a number here and nowhere else.

Login counts every request per address, plus wrong passwords per address and account; an
honest person is never slowed down. Sign-up counts every request per address. Emailed links
are limited per address and per account, so nobody can flood an inbox through podi.
"""

from __future__ import annotations

from backend.src.schemas import Rule
from backend.src.security.ratelimit import digest

MINUTE = 60
HOUR = 3600


def login_attempts(ip: str) -> Rule:
    """Every login from one address: stops a script cycling through many accounts."""
    return Rule(f"login:{ip}", 30, 10 * MINUTE)


def login_failures(ip: str, email: str) -> Rule:
    """Wrong passwords for one account from one address. Per address on purpose: a limit on
    the account alone would let a stranger lock the owner out."""
    return Rule(f"login-fail:{ip}:{digest(email)}", 5, 10 * MINUTE)


def register_attempts(ip: str) -> Rule:
    return Rule(f"register:{ip}", 5, HOUR)


def forgot_password_ip(ip: str) -> Rule:
    return Rule(f"forgot:{ip}", 5, HOUR)


def forgot_password_email(email: str) -> Rule:
    """Reset emails to one inbox, whoever asks for them."""
    return Rule(f"forgot-email:{digest(email)}", 3, HOUR)


def link_failures(ip: str) -> Rule:
    """Wrong or used links from one address: stops guessing tokens."""
    return Rule(f"link-fail:{ip}", 10, 15 * MINUTE)


def verification_sends(user_id: int) -> list[Rule]:
    """Confirmation emails one account can ask for: one a minute, five an hour."""
    return [Rule(f"verify-send-min:{user_id}", 1, MINUTE), Rule(f"verify-send:{user_id}", 5, HOUR)]
