"""One scan pass on recorded candles, with offline plug-ins."""

from __future__ import annotations

from pathlib import Path
from typing import cast

import pytest

from backend.src.engine import Scanner, SentSignals
from backend.src.engine.scanner import is_fresh
from backend.src.schemas import ScanConfig
from tests.backend.engine.fakes import RECORDED, Inbox, config, plugins, replay_clock

pytestmark = pytest.mark.skipif(not RECORDED.exists(), reason="no recorded candles")


def scanner() -> Scanner:
    s = Scanner(config(), plugins())
    s.clock = replay_clock
    return s


def test_universe_uses_the_filter_and_remembers_ticks() -> None:
    s = scanner()
    assert s.universe() == ["ETHUSDT", "SOLUSDT"]
    assert s.ticks["SOLUSDT"] == "0.010"


def test_new_signal_is_sent_once(tmp_path: Path) -> None:
    s, sent = scanner(), SentSignals(tmp_path / "sent.json")
    s.markets()
    first = s.scan(["SOLUSDT"], sent)
    second = s.scan(["SOLUSDT"], sent)
    inbox = cast(Inbox, s.plugins.notifier)
    assert len(first.sent) == 1 and not second.sent
    assert inbox.sent[0].splitlines()[0] == "SOLUSDT SHORT 30m"
    assert "Entry 54.46" in inbox.sent[0] and "Tag: solusdt" in inbox.sent[0]
    assert (tmp_path / "sent.json").exists()


def test_errors_and_short_history_are_counted(tmp_path: Path) -> None:
    report = Scanner(ScanConfig(min_bars=10_000), plugins()).scan(
        ["SOLUSDT", "BADUSDT"], SentSignals(tmp_path / "s.json"))
    assert (report.coins, report.failed, report.skipped, report.sent) == (2, 1, 1, [])


def test_a_signal_is_not_sent_once_a_newer_candle_has_closed(tmp_path: Path) -> None:
    s = scanner()
    s.clock = lambda: 4_000_000_000.0  # long after the recorded candles
    report = s.scan(["SOLUSDT"], SentSignals(tmp_path / "sent.json"))
    assert report.stale == 1 and not report.sent and not cast(Inbox, s.plugins.notifier).sent


def test_coins_after_the_deadline_wait_for_the_next_scan(tmp_path: Path) -> None:
    s = scanner()
    report = s.scan(["SOLUSDT", "ETHUSDT"], SentSignals(tmp_path / "sent.json"), deadline=-1.0)
    assert report.late == 2 and not report.sent


def test_fresh_until_the_next_candle_closes(tmp_path: Path) -> None:
    [signal] = scanner().scan(["SOLUSDT"], SentSignals(tmp_path / "sent.json")).sent
    closes = signal.candle_open_time / 1000 + 1800
    assert is_fresh(signal, closes + 1799) and not is_fresh(signal, closes + 1800)
