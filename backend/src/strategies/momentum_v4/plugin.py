"""Momentum v4 as a Strategy plug-in: the engine's view of `analyze()`."""

from __future__ import annotations

from typing import Any

import pandas as pd

from backend.src.schemas import (
    MomentumResult,
    MomentumV4Settings,
    Side,
    Signal,
    SignalEvent,
    SignalKind,
    StrategyResult,
    Timeframe,
    TimeframeNeed,
)
from backend.src.strategies.base import Strategy
from backend.src.strategies.momentum_v4.strategy import analyze
from backend.src.strategies.momentum_v4.text import condition_text, levels_text, state_lines

BARS: dict[str, int] = {"4h": 200}  # every other timeframe: DEFAULT_BARS
DEFAULT_BARS = 300
CONTEXT_KEYS = ("eff", "h_reg", "h1_reg", "width", "dist_r", "dist_s")


def bars_for(timeframe: Timeframe) -> int:
    return BARS.get(timeframe, DEFAULT_BARS)


def to_signal(symbol: str, timeframe: Timeframe, event: SignalEvent) -> Signal:
    """One `analyze()` event in the shared signal format."""
    return Signal(
        symbol=symbol,
        timeframe=timeframe,
        side=Side(event["dir"]),
        kind=SignalKind(event["kind"]),
        half_size=event["half"],
        entry=event["entry"],
        sl=event["sl"],
        tp1=event["tp1"],
        tp2=event["tp2"],
        candle_open_time=int(event["ot"]),
        headline=f"Condition: {condition_text(event)}",
        notes=[levels_text(event)],
        context={key: event[key] for key in CONTEXT_KEYS},
    )


class MomentumV4(Strategy):
    """SMA 50 trend with EMA 9 pullbacks, regime filter and range signals (Light variant)."""

    name = "momentum_v4"
    settings_model = MomentumV4Settings
    settings: MomentumV4Settings

    def requirements(self, timeframe: Timeframe) -> list[TimeframeNeed]:
        tfs: dict[Timeframe, None] = dict.fromkeys([timeframe, self.settings.regime_tf, self.settings.sr_tf])
        return [TimeframeNeed(tf, bars_for(tf)) for tf in tfs]

    def evaluate(
        self, symbol: str, timeframe: Timeframe, frames: dict[str, pd.DataFrame]
    ) -> StrategyResult:
        result = self.run(frames[timeframe], frames[self.settings.regime_tf], frames[self.settings.sr_tf])
        signals = [to_signal(symbol, timeframe, event) for event in result["events"]]
        state = {key: value for key, value in result.items() if key != "events"}
        return StrategyResult(signals=signals, state=state)

    def run(self, base: pd.DataFrame, regime: pd.DataFrame, sr: pd.DataFrame) -> MomentumResult:
        """The raw `analyze()` result with these settings."""
        return analyze(base, regime, sr, self.settings.model_dump())

    def describe(self, state: dict[str, Any]) -> list[str]:
        return state_lines(state)
