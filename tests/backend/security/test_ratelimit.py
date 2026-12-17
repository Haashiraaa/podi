"""The database-backed rate limiter."""

from __future__ import annotations

from types import SimpleNamespace
from typing import cast

import pytest
from fastapi import Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.src.db.orm.tables import RateLimitEvent
from backend.src.exceptions.errors import RequestRateLimited
from backend.src.schemas import Rule
from backend.src.security.ratelimit import RateLimiter, client_ip, digest

RULE = Rule("test:bucket", 3, 600)


def events(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(RateLimitEvent)) or 0


def test_consume_refuses_past_the_limit_without_counting_the_refusal(db: Session) -> None:
    limiter = RateLimiter(lambda: db)
    for _ in range(3):
        limiter.consume([RULE])
    with pytest.raises(RequestRateLimited) as caught:
        limiter.consume([RULE])
    assert 1 <= caught.value.retry_after <= 600 and "minute" in str(caught.value)
    assert events(db) == 3


def test_check_counts_only_hits(db: Session) -> None:
    limiter = RateLimiter(lambda: db)
    limiter.check([RULE])
    assert events(db) == 0
    for _ in range(3):
        limiter.hit([RULE])
    with pytest.raises(RequestRateLimited):
        limiter.check([RULE])


def test_buckets_are_separate(db: Session) -> None:
    limiter = RateLimiter(lambda: db)
    for _ in range(3):
        limiter.consume([RULE])
    limiter.consume([Rule("test:other", 3, 600)])


def request_from(host: str) -> Request:
    return cast(Request, SimpleNamespace(client=SimpleNamespace(host=host)))


def test_ipv6_addresses_are_grouped_by_64() -> None:
    assert client_ip(request_from("2001:db8::1")) == client_ip(request_from("2001:db8::ffff"))
    assert client_ip(request_from("203.0.113.7")) == "203.0.113.7"


def test_emails_are_hashed_in_buckets() -> None:
    assert "me@example.com" not in digest("Me@Example.com")
    assert digest("Me@Example.com ") == digest("me@example.com")
