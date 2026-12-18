"""Reads and writes the scanner needs. Callers own the session and commit."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from backend.src.db.orm.tables import NotifierChannel, ScanSetup, SignalRow, User
from backend.src.schemas import ScanConfig, Signal


def add_user(session: Session, email: str, password_hash: str, is_admin: bool = False) -> User:
    user = User(email=email.strip().lower(), password_hash=password_hash, is_admin=is_admin)
    session.add(user)
    session.flush()
    return user


def user_by_email(session: Session, email: str) -> User | None:
    return session.scalar(select(User).where(User.email == email.strip().lower()))


def add_setup(session: Session, user_id: int, name: str, config: ScanConfig) -> ScanSetup:
    setup = ScanSetup(user_id=user_id, name=name, config=config.model_dump(mode="json"))
    session.add(setup)
    session.flush()
    return setup


def enabled_setups(session: Session) -> list[ScanSetup]:
    """Every setup the scheduler should run, oldest first."""
    query = (select(ScanSetup).join(User).where(ScanSetup.enabled, User.is_active)
             .order_by(ScanSetup.id))
    return list(session.scalars(query))


def setup_config(setup: ScanSetup) -> ScanConfig:
    return ScanConfig.model_validate(setup.config)


def signal_values(setup_id: int, signal: Signal) -> dict[str, Any]:
    return {
        "setup_id": setup_id,
        "symbol": signal.symbol,
        "timeframe": signal.timeframe,
        "side": int(signal.side),
        "kind": signal.kind.value,
        "candle_open_time": signal.candle_open_time,
        "payload": signal.model_dump(mode="json"),
    }


def record_signal(session: Session, setup_id: int, signal: Signal) -> int | None:
    """Stores a signal once. Returns its id, or None when this candle's signal is already stored."""
    query = insert(SignalRow).values(signal_values(setup_id, signal))
    query = query.on_conflict_do_nothing(constraint="uq_signals_setup_candle")
    return session.scalar(query.returning(SignalRow.id))


def was_sent(session: Session, setup_id: int, signal: Signal) -> bool:
    """True when this setup already delivered this coin's signal on this candle."""
    query = select(SignalRow.sent_at).where(
        SignalRow.setup_id == setup_id,
        SignalRow.symbol == signal.symbol,
        SignalRow.candle_open_time == signal.candle_open_time,
    )
    return session.scalar(query) is not None


def save_signal(session: Session, setup_id: int, signal: Signal, sent: bool) -> None:
    """Stores or updates a signal after a delivery attempt. A sent time, once set, stays."""
    row = signal_values(setup_id, signal) | {"sent_at": datetime.now(UTC) if sent else None}
    query = insert(SignalRow).values(row)
    query = query.on_conflict_do_update(
        constraint="uq_signals_setup_candle",
        set_={"payload": query.excluded.payload,
              "sent_at": func.coalesce(SignalRow.sent_at, query.excluded.sent_at)},
    )
    session.execute(query)


def mark_sent(session: Session, signal_id: int) -> None:
    query = update(SignalRow).where(SignalRow.id == signal_id).values(sent_at=datetime.now(UTC))
    session.execute(query)


def recent_signals(session: Session, setup_id: int, limit: int = 50) -> list[SignalRow]:
    query = (
        select(SignalRow)
        .where(SignalRow.setup_id == setup_id)
        .order_by(SignalRow.created_at.desc(), SignalRow.id.desc())
        .limit(limit)
    )
    return list(session.scalars(query))


def user_setups(session: Session, user_id: int) -> list[ScanSetup]:
    query = select(ScanSetup).where(ScanSetup.user_id == user_id).order_by(ScanSetup.id)
    return list(session.scalars(query))


def user_setup(session: Session, user_id: int, setup_id: int) -> ScanSetup | None:
    """The setup, only if it belongs to that user."""
    setup = session.get(ScanSetup, setup_id)
    return setup if setup is not None and setup.user_id == user_id else None


def add_channel(
    session: Session, user_id: int, name: str, kind: str, settings: dict[str, Any], sealed: str
) -> NotifierChannel:
    """A notifier channel. `sealed` is its secret settings, already encrypted."""
    channel = NotifierChannel(user_id=user_id, name=name, kind=kind, settings=settings, secrets=sealed)
    session.add(channel)
    session.flush()
    return channel


def user_channels(session: Session, user_id: int) -> list[NotifierChannel]:
    query = select(NotifierChannel).where(NotifierChannel.user_id == user_id).order_by(NotifierChannel.id)
    return list(session.scalars(query))


def user_channel(session: Session, user_id: int, channel_id: int) -> NotifierChannel | None:
    """The channel, only if it belongs to that user."""
    channel = session.get(NotifierChannel, channel_id)
    return channel if channel is not None and channel.user_id == user_id else None


def setups_using(session: Session, channel_id: int) -> list[str]:
    """Names of the setups that send to this channel."""
    return list(session.scalars(select(ScanSetup.name).where(ScanSetup.channel_id == channel_id)))


def count_setups(session: Session, user_id: int) -> int:
    return session.scalar(select(func.count()).where(ScanSetup.user_id == user_id)) or 0


def count_channels(session: Session, user_id: int) -> int:
    return session.scalar(select(func.count()).where(NotifierChannel.user_id == user_id)) or 0


def lock_user(session: Session, user_id: int) -> None:
    """Holds the user's row until commit, so two requests can't both take the last free place."""
    session.execute(select(User.id).where(User.id == user_id).with_for_update())


def all_users(session: Session) -> list[User]:
    return list(session.scalars(select(User).order_by(User.id)))
