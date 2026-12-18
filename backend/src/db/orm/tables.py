"""Every table. A change here needs a migration: alembic revision --autogenerate -m "..."."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.src.db.orm.base import Base


def id_column() -> Mapped[int]:
    return mapped_column(BigInteger, Identity(always=True), primary_key=True)


def created_column() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


class User(Base):
    """An account. password_changed_at cancels every login token issued before it (api/deps.py)."""

    __tablename__ = "users"
    __table_args__ = (CheckConstraint("email = lower(email)", name="email_lower_case"),)

    id: Mapped[int] = id_column()
    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    is_admin: Mapped[bool] = mapped_column(Boolean, server_default=false())
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=true())
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # set by an admin; empty means the server default (DEFAULT_MAX_SETUPS / _CHANNELS)
    max_setups: Mapped[int | None] = mapped_column(SmallInteger)
    max_channels: Mapped[int | None] = mapped_column(SmallInteger)
    created_at: Mapped[datetime] = created_column()

    setups: Mapped[list[ScanSetup]] = relationship(back_populates="user", passive_deletes=True)
    channels: Mapped[list[NotifierChannel]] = relationship(back_populates="user", passive_deletes=True)


class NotifierChannel(Base):
    """Where one user's signals go: a notifier plug-in with its settings. Secret settings
    (bot tokens) are kept apart, encrypted, as one Fernet token of their JSON."""

    __tablename__ = "notifier_channels"
    __table_args__ = (UniqueConstraint("user_id", "name"),)

    id: Mapped[int] = id_column()
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    kind: Mapped[str] = mapped_column(String(50))  # the notifier plug-in's name, e.g. telegram
    settings: Mapped[dict[str, Any]] = mapped_column(JSONB)  # everything but the secrets
    secrets: Mapped[str] = mapped_column(Text)  # encrypted JSON (security/crypto.py)
    created_at: Mapped[datetime] = created_column()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user: Mapped[User] = relationship(back_populates="channels")


class ScanSetup(Base):
    """One user's scan: which plug-ins, with which settings (a ScanConfig as JSON)."""

    __tablename__ = "scan_setups"
    __table_args__ = (UniqueConstraint("user_id", "name"),)

    id: Mapped[int] = id_column()
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    enabled: Mapped[bool] = mapped_column(Boolean, server_default=true())
    config: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # when set, signals go to this channel instead of config's notifier; a used channel can't be deleted
    channel_id: Mapped[int | None] = mapped_column(
        ForeignKey("notifier_channels.id", ondelete="RESTRICT"), index=True
    )
    created_at: Mapped[datetime] = created_column()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user: Mapped[User] = relationship(back_populates="setups")
    channel: Mapped[NotifierChannel | None] = relationship()


class SignalRow(Base):
    """A signal a setup found. One per setup, coin and candle, so nothing is sent twice."""

    __tablename__ = "signals"
    __table_args__ = (
        UniqueConstraint("setup_id", "symbol", "candle_open_time", name="uq_signals_setup_candle"),
        CheckConstraint("side IN (-1, 1)", name="side_long_or_short"),
        Index("ix_signals_setup_id_created_at", "setup_id", "created_at"),
    )

    id: Mapped[int] = id_column()
    setup_id: Mapped[int] = mapped_column(ForeignKey("scan_setups.id", ondelete="CASCADE"))
    symbol: Mapped[str] = mapped_column(String(32))
    timeframe: Mapped[str] = mapped_column(String(8))
    side: Mapped[int] = mapped_column(SmallInteger)
    kind: Mapped[str] = mapped_column(String(16))
    candle_open_time: Mapped[int] = mapped_column(BigInteger)  # ms since the epoch
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)  # the whole Signal
    created_at: Mapped[datetime] = created_column()
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RateLimitEvent(Base):
    """One counted attempt, for the rate limiter (security/ratelimit.py). Kept in Postgres
    rather than memory so every API worker sees the same counts and a restart forgets none.
    Rows older than a day are pruned now and then."""

    __tablename__ = "rate_limit_events"
    __table_args__ = (
        Index("ix_rate_limit_events_bucket_created_at", "bucket", "created_at"),
        Index("ix_rate_limit_events_created_at", "created_at"),
    )

    id: Mapped[int] = id_column()
    bucket: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = created_column()


class AuthToken(Base):
    """A single-use token from an emailed link (security/mail_tokens.py). Only its SHA-256 is
    kept. `email` is the address it was sent to: the link stops working if the account's
    address changes."""

    __tablename__ = "auth_tokens"
    __table_args__ = (
        CheckConstraint("purpose IN ('PASSWORD_RESET', 'EMAIL_VERIFY')", name="purpose_known"),
        Index("ix_auth_tokens_user_id_purpose", "user_id", "purpose"),
    )

    id: Mapped[int] = id_column()
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    purpose: Mapped[str] = mapped_column(String(20))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    email: Mapped[str] = mapped_column(String(320))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_column()
