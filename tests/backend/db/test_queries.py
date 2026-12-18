"""Users, scan setups and signals in Postgres."""

from __future__ import annotations

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.src.db import queries
from backend.src.db.orm.tables import ScanSetup, SignalRow
from backend.src.schemas import PluginChoice, ScanConfig, Side, Signal, SignalKind


def signal(open_time: int = 1_700_000_000_000) -> Signal:
    return Signal(symbol="SOLUSDT", timeframe="30m", side=Side.SHORT, kind=SignalKind.TREND,
                  entry=54.46, sl=55.11, tp1=53.81, tp2=53.16, candle_open_time=open_time)


def setup(db: Session, name: str = "main") -> ScanSetup:
    user = queries.add_user(db, " Me@Example.com ", "hash")
    config = ScanConfig(timeframe="15m", coin_filter=PluginChoice(name="volume", settings={"top_n": 20}))
    return queries.add_setup(db, user.id, name, config)


def test_setup_config_round_trips(db: Session) -> None:
    saved = setup(db)
    config = queries.setup_config(saved)
    assert config.timeframe == "15m"
    assert config.coin_filter.settings == {"top_n": 20}
    assert saved.user.email == "me@example.com"


def test_only_enabled_setups_are_scheduled(db: Session) -> None:
    on = setup(db)
    off = queries.add_setup(db, on.user_id, "paused", ScanConfig())
    off.enabled = False
    db.flush()
    assert [s.id for s in queries.enabled_setups(db)] == [on.id]


def test_a_switched_off_accounts_setups_stop(db: Session) -> None:
    saved = setup(db)
    saved.user.is_active = False
    db.flush()
    assert queries.enabled_setups(db) == []


def test_a_signal_is_stored_once_per_candle(db: Session) -> None:
    saved = setup(db)
    first = queries.record_signal(db, saved.id, signal())
    again = queries.record_signal(db, saved.id, signal())
    later = queries.record_signal(db, saved.id, signal(open_time=1_700_001_800_000))
    assert first is not None and again is None and later is not None


def test_mark_sent_and_read_back(db: Session) -> None:
    saved = setup(db)
    signal_id = queries.record_signal(db, saved.id, signal())
    assert signal_id is not None
    queries.mark_sent(db, signal_id)
    rows = queries.recent_signals(db, saved.id)
    assert [r.id for r in rows] == [signal_id]
    assert rows[0].sent_at is not None
    assert Signal.model_validate(rows[0].payload) == signal()


def test_emails_must_be_unique(db: Session) -> None:
    setup(db)
    with pytest.raises(IntegrityError):
        queries.add_user(db, "me@example.com", "other")


def test_deleting_a_setup_deletes_its_signals(db: Session) -> None:
    saved = setup(db)
    queries.record_signal(db, saved.id, signal())
    db.delete(saved)
    db.flush()
    assert db.query(SignalRow).count() == 0


def test_save_signal_keeps_the_first_sent_time(db: Session) -> None:
    saved = setup(db)
    queries.save_signal(db, saved.id, signal(), sent=False)
    assert not queries.was_sent(db, saved.id, signal())
    queries.save_signal(db, saved.id, signal(), sent=True)
    first = queries.recent_signals(db, saved.id)[0].sent_at
    queries.save_signal(db, saved.id, signal(), sent=False)
    db.expire_all()
    rows = queries.recent_signals(db, saved.id)
    assert queries.was_sent(db, saved.id, signal()) and len(rows) == 1 and rows[0].sent_at == first
