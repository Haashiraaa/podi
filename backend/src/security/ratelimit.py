"""Sliding-window rate limits kept in Postgres (table rate_limit_events), like Kairon's.

A bucket is a string such as "login:203.0.113.7"; a Rule says how many events it may hold
within a window. Events are written in their own short transaction, so they count even when
the request fails. Time comes from the database clock, so every worker agrees on "now".

    consume(rules)  every request counts; a refused one is not recorded, so hammering a
                    blocked route does not extend the block
    check + hit     only failures count: check() before the work, hit() when it fails
"""

from __future__ import annotations

import hashlib
import ipaddress
import random
from collections.abc import Callable, Sequence

from fastapi import Request
from sqlalchemy import delete, func, insert, select, text
from sqlalchemy.orm import Session

from backend.src.db.orm.tables import RateLimitEvent
from backend.src.db.session import create_session
from backend.src.exceptions.errors import RequestRateLimited
from backend.src.schemas import Rule

PRUNE_ODDS = 0.02  # prune old rows on about 1 write in 50
PRUNE_AFTER_S = 24 * 3600  # longer than any window


def client_ip(request: Request) -> str:
    """The caller's address. IPv6 is grouped by /64, because one person controls a whole
    /64. Behind a proxy, run uvicorn with --proxy-headers so this is the real client."""
    host = request.client.host if request.client else "unknown"
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        return host
    if isinstance(addr, ipaddress.IPv6Address):
        return str(ipaddress.ip_network(f"{addr}/64", strict=False).network_address)
    return str(addr)


def digest(value: str) -> str:
    """Emails go into bucket names hashed, never as plain text."""
    return hashlib.sha256(value.strip().lower().encode()).hexdigest()[:32]


def window_start(seconds: int) -> object:
    return func.now() - func.make_interval(0, 0, 0, 0, 0, 0, seconds)


class RateLimiter:
    """Counts events in the database. `sessions` makes a session (tests pass their own)."""

    def __init__(self, sessions: Callable[[], Session] = create_session) -> None:
        self.sessions = sessions

    def check(self, rules: Sequence[Rule]) -> None:
        """Raises RequestRateLimited if any rule is full. Records nothing."""
        with self.sessions() as session:
            wait = blocked(session, rules)
        if wait:
            raise RequestRateLimited(wait)

    def hit(self, rules: Sequence[Rule]) -> None:
        """Records one event on every rule."""
        with self.sessions() as session:
            lock(session, rules)
            record(session, rules)
            session.commit()

    def consume(self, rules: Sequence[Rule]) -> None:
        """Counts this request, or raises RequestRateLimited without counting it."""
        with self.sessions() as session:
            lock(session, rules)
            wait = blocked(session, rules)
            if not wait:
                record(session, rules)
            session.commit()
        if wait:
            raise RequestRateLimited(wait)


def lock(session: Session, rules: Sequence[Rule]) -> None:
    """One lock per bucket until commit, taken in order so two requests never deadlock."""
    for bucket in sorted({r.bucket for r in rules}):
        session.execute(text("SELECT pg_advisory_xact_lock(hashtext(:b))"), {"b": bucket})


def retry_after(session: Session, rule: Rule) -> int:
    """0 when the rule allows another event, else seconds until it will."""
    times = session.scalars(
        select(RateLimitEvent.created_at)
        .where(RateLimitEvent.bucket == rule.bucket, RateLimitEvent.created_at > window_start(rule.window))
        .order_by(RateLimitEvent.created_at.desc())
        .limit(rule.limit)
    ).all()
    if len(times) < rule.limit:
        return 0
    now = session.execute(select(func.now())).scalar_one()
    left = (times[-1] - now).total_seconds() + rule.window  # the oldest of them expires first
    return max(1, int(left + 0.999))


def blocked(session: Session, rules: Sequence[Rule]) -> int:
    return max((retry_after(session, rule) for rule in rules), default=0)


def record(session: Session, rules: Sequence[Rule]) -> None:
    session.execute(insert(RateLimitEvent), [{"bucket": rule.bucket} for rule in rules])
    if random.random() < PRUNE_ODDS:
        session.execute(delete(RateLimitEvent).where(RateLimitEvent.created_at < window_start(PRUNE_AFTER_S)))


def get_limiter() -> RateLimiter:
    """FastAPI dependency; tests override it to count inside their own session."""
    return RateLimiter()
