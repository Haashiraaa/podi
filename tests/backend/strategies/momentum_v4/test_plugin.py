"""Momentum v4 as a Strategy plug-in gives the same signals as `analyze()`."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.src.schemas import MomentumV4Settings, Side, SignalKind, TimeframeNeed
from backend.src.strategies.base import Strategy
from backend.src.strategies.momentum_v4 import MomentumV4
from tests.backend.strategies.momentum_v4.test_recorded import FILES, frame, same


def test_registered_under_its_name() -> None:
    assert Strategy.get("momentum_v4") is MomentumV4


def test_requirements_follow_the_settings() -> None:
    assert MomentumV4().requirements("30m") == [
        TimeframeNeed("30m", 300), TimeframeNeed("4h", 200), TimeframeNeed("1h", 300)]
    same_tf = MomentumV4({"regime_tf": "1h"}).requirements("1h")
    assert same_tf == [TimeframeNeed("1h", 300)]


def test_settings_are_checked() -> None:
    assert MomentumV4().settings == MomentumV4Settings()
    with pytest.raises(ValueError):
        MomentumV4({"no_such_setting": 1})


@pytest.mark.skipif(not FILES, reason="no recorded candles yet")
@pytest.mark.parametrize("path", FILES, ids=[p.stem for p in FILES])
def test_signals_match_the_recorded_ones(path: Path) -> None:
    data = json.loads(path.read_text())
    candles, expected = data["candles"], data["expected"]
    frames = {"30m": frame(candles["base"]), "4h": frame(candles["regime"]), "1h": frame(candles["sr"])}
    result = MomentumV4().evaluate("X", "30m", frames)
    events = expected["events"]
    assert len(result.signals) == len(events)
    for sig, ev in zip(result.signals, events, strict=True):
        assert (sig.side, sig.kind, sig.candle_open_time) == (Side(ev["dir"]), SignalKind(ev["kind"]), ev["ot"])
        assert same([sig.entry, sig.sl, sig.tp1, sig.tp2], [ev["entry"], ev["sl"], ev["tp1"], ev["tp2"]])
    assert same(result.state, {k: v for k, v in expected.items() if k != "events"})
