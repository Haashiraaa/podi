"""Every rate limit the API enforces, in one place. Change a number here and nowhere else.

Login counts every request per address, plus wrong passwords per address and account; an
honest person is never slowed down. Sign-up counts every request per address.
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
