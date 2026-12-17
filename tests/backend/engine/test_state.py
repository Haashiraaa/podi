"""Remembering sent signals across restarts: the JSON file of the command line."""

from __future__ import annotations

from pathlib import Path

from backend.src.engine.state import SentSignals
from backend.src.schemas import Side, Signal, SignalKind


def sig(symbol: str, open_time: int) -> Signal:
    return Signal(symbol=symbol, timeframe="30m", side=Side.LONG, kind=SignalKind.TREND,
                  entry=1, sl=0.9, tp1=1.1, tp2=1.2, candle_open_time=open_time)


def test_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "sent.json"
    sent = SentSignals(path)
    assert sent.is_new(sig("BTCUSDT", 1))
    sent.record(sig("BTCUSDT", 1), sent=True)
    sent.save()
    again = SentSignals(path)
    assert not again.is_new(sig("BTCUSDT", 1))
    assert again.is_new(sig("BTCUSDT", 2))


def test_failed_delivery_is_tried_again(tmp_path: Path) -> None:
    sent = SentSignals(tmp_path / "sent.json")
    sent.record(sig("BTCUSDT", 1), sent=False)
    assert sent.is_new(sig("BTCUSDT", 1))


def test_dry_run_writes_nothing(tmp_path: Path) -> None:
    path = tmp_path / "sent.json"
    sent = SentSignals(path, persist=False)
    sent.record(sig("BTCUSDT", 1), sent=True)
    sent.save()
    assert not path.exists()


def test_broken_file_starts_empty(tmp_path: Path) -> None:
    path = tmp_path / "sent.json"
    path.write_text("{not json")
    assert SentSignals(path).last == {}
