"""Remembering sent signals across restarts."""

from __future__ import annotations

from pathlib import Path

from backend.src.engine.state import SentSignals


def test_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "sent.json"
    sent = SentSignals(path)
    assert sent.is_new("BTCUSDT", 1)
    sent.mark("BTCUSDT", 1)
    sent.save()
    again = SentSignals(path)
    assert not again.is_new("BTCUSDT", 1)
    assert again.is_new("BTCUSDT", 2)


def test_dry_run_writes_nothing(tmp_path: Path) -> None:
    path = tmp_path / "sent.json"
    sent = SentSignals(path, persist=False)
    sent.mark("BTCUSDT", 1)
    sent.save()
    assert not path.exists()


def test_broken_file_starts_empty(tmp_path: Path) -> None:
    path = tmp_path / "sent.json"
    path.write_text("{not json")
    assert SentSignals(path).last == {}
