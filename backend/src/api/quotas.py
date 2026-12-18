"""How many setups and channels each person may have.

The number is the admin's choice for that person (users.max_setups / max_channels), or else
the server default (DEFAULT_MAX_SETUPS / DEFAULT_MAX_CHANNELS). Admins have no limit. A lower
limit keeps what someone already has; they just can't add more until they are under it.
"""

from __future__ import annotations

from collections.abc import Callable

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.src.api.schemas import LimitsOut, UsageOut
from backend.src.config import get_settings
from backend.src.db import queries
from backend.src.db.orm.tables import User
from backend.src.schemas import Resource

COUNTERS: dict[Resource, Callable[[Session, int], int]] = {
    Resource.SETUPS: queries.count_setups,
    Resource.CHANNELS: queries.count_channels,
}


def limit_of(user: User, resource: Resource) -> int | None:
    """The most this user may have, or None for no limit."""
    if user.is_admin:
        return None
    settings = get_settings()
    if resource is Resource.SETUPS:
        return settings.default_max_setups if user.max_setups is None else user.max_setups
    return settings.default_max_channels if user.max_channels is None else user.max_channels


def usage(db: Session, user: User, resource: Resource) -> UsageOut:
    return UsageOut(used=COUNTERS[resource](db, user.id), limit=limit_of(user, resource))


def limits_of(db: Session, user: User) -> LimitsOut:
    return LimitsOut(setups=usage(db, user, Resource.SETUPS), channels=usage(db, user, Resource.CHANNELS))


def require_room(db: Session, user: User, resource: Resource) -> None:
    """403 when the user already has as many as allowed. Locks the user's row first, so the
    count holds until the caller commits."""
    queries.lock_user(db, user.id)
    now = usage(db, user, resource)
    if now.limit is not None and now.used >= now.limit:
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            f"You've reached your limit of {now.limit} {resource.value}. "
                            "Delete one, or ask an admin for more.")
