"""The scheduler on a real database, with the offline plug-ins and recorded candles."""

from __future__ import annotations

from typing import cast

import pytest
from cryptography.fernet import Fernet
from sqlalchemy.orm import Session

from backend.src.db import queries
from backend.src.db.orm.tables import ScanSetup
from backend.src.engine import Scanner
from backend.src.notifiers.channels import seal, split_settings
from backend.src.schemas import ScanConfig
from backend.src.security.crypto import Crypto
from backend.src.workers import scheduler as scheduler_module
from backend.src.workers.scheduler import Scheduler, closes_at, current_tick
from tests.backend.engine.fakes import RECORDED, Inbox, plugins, replay_clock

HALF_HOUR = 1_800_000_000 // 1800 * 1800  # a :00 or :30 mark, in seconds
QUARTER_ONLY = HALF_HOUR + 900  # a :15 or :45 mark


def test_closes_at_follows_the_timeframe() -> None:
    assert closes_at("15m", QUARTER_ONLY) and not closes_at("30m", QUARTER_ONLY)
    assert closes_at("30m", HALF_HOUR)


def test_current_tick_ignores_the_scan_delay() -> None:
    assert current_tick(HALF_HOUR + 6.5) == HALF_HOUR
    assert current_tick(HALF_HOUR + 899) == HALF_HOUR


class Built:
    """Builds offline scanners and remembers them, so tests can read their inboxes."""

    def __init__(self) -> None:
        self.scanners: list[Scanner] = []

    def __call__(self, config: ScanConfig) -> Scanner:
        scanner = Scanner(config.model_copy(update={"min_bars": 100}), plugins())
        scanner.clock = replay_clock
        self.scanners.append(scanner)
        return scanner

    def inbox(self, index: int = -1) -> Inbox:
        return cast(Inbox, self.scanners[index].plugins.notifier)


def add(db: Session, name: str = "main", timeframe: str = "30m") -> ScanSetup:
    user = queries.user_by_email(db, "me@example.com") or queries.add_user(db, "me@example.com", "!")
    setup = queries.add_setup(db, user.id, name, ScanConfig.model_validate({"timeframe": timeframe}))
    db.commit()
    return setup


@pytest.fixture
def built() -> Built:
    if not RECORDED.exists():
        pytest.skip("no recorded candles")
    return Built()


def test_a_due_setup_is_scanned_and_its_signal_stored_once(db: Session, built: Built) -> None:
    setup = add(db)
    scheduler = Scheduler(sessions=lambda: db, build=built)
    assert scheduler.tick(HALF_HOUR) == 1
    assert scheduler.tick(HALF_HOUR) == 1
    assert len(built.inbox().sent) == 2  # ETH and SOL (same recorded candles); none twice
    rows = queries.recent_signals(db, setup.id)
    assert sorted(r.symbol for r in rows) == ["ETHUSDT", "SOLUSDT"]
    assert all(r.sent_at is not None for r in rows)


def test_only_setups_whose_candle_closed_run(db: Session, built: Built) -> None:
    add(db, "half-hour", "30m")
    add(db, "quarter", "15m")
    assert Scheduler(sessions=lambda: db, build=built).tick(QUARTER_ONLY) == 1


def test_edited_setup_gets_a_new_scanner_and_broken_ones_are_skipped(db: Session, built: Built) -> None:
    setup = add(db)
    add(db, "broken")
    broken = queries.enabled_setups(db)[1]
    broken.config = {"timeframe": "3m"}
    db.commit()
    scheduler = Scheduler(sessions=lambda: db, build=built)
    scheduler.tick(HALF_HOUR)
    assert list(scheduler.runners) == [setup.id]
    edited = db.get_one(ScanSetup, setup.id)  # the tick closed the session, so load it again
    edited.config = ScanConfig(timeframe="30m", workers=2).model_dump(mode="json")
    db.commit()
    scheduler.tick(HALF_HOUR)
    assert len(built.scanners) == 2 and scheduler.runners[setup.id].scanner.config.workers == 2


def test_a_setup_with_a_channel_sends_through_it(db: Session) -> None:
    setup = add(db)
    public, secret = split_settings("telegram", {"bot_token": "123:secret", "chat_id": "42"})
    channel = queries.add_channel(db, setup.user_id, "bot", "telegram", public, seal(secret))
    setup.channel_id = channel.id
    db.commit()
    [row] = Scheduler(sessions=lambda: db).load_setups()
    assert row.config.notifier.name == "telegram"
    assert row.config.notifier.settings == {"bot_token": "123:secret", "chat_id": "42"}


def test_a_channel_that_cannot_be_decrypted_is_skipped(db: Session) -> None:
    setup = add(db)
    channel = queries.add_channel(db, setup.user_id, "bot", "telegram", {}, Crypto(Fernet.generate_key().decode()).encrypt("{}"))
    setup.channel_id = channel.id
    db.commit()
    assert Scheduler(sessions=lambda: db).load_setups() == []


def no_network() -> list[str]:
    raise RuntimeError("no network")


def test_failures_are_saved_and_never_stop_the_others(db: Session, built: Built, monkeypatch: pytest.MonkeyPatch) -> None:
    saved: list[str] = []
    monkeypatch.setattr(scheduler_module, "report_error", lambda message, exc, context: saved.append(context))
    unbuildable, failing, good = add(db, "unbuildable"), add(db, "failing"), add(db, "good")

    def build(config: ScanConfig) -> Scanner:
        if config.workers == 3:
            raise RuntimeError("bad plug-in")
        scanner = built(config)
        if config.workers == 4:
            scanner.universe = no_network  # type: ignore[method-assign]
        return scanner

    for setup, workers in ((unbuildable, 3), (failing, 4)):
        db.get_one(ScanSetup, setup.id).config = ScanConfig(workers=workers).model_dump(mode="json")
    db.commit()
    assert Scheduler(sessions=lambda: db, build=build).tick(HALF_HOUR) == 2
    assert saved == [f"scheduler: setup {unbuildable.id} build", f"scheduler: setup {failing.id} scan"]
    assert queries.recent_signals(db, good.id)
