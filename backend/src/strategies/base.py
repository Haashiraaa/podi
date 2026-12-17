"""What every strategy plug-in looks like."""

from __future__ import annotations

from abc import abstractmethod
from typing import Any, ClassVar

import pandas as pd

from backend.src.plugins import Plugin
from backend.src.schemas import StrategyResult, Timeframe, TimeframeNeed


class Strategy(Plugin):
    """Turns candles into signals in the shared format.

    The engine asks `requirements()` which candles to fetch, then passes them to `evaluate()`
    keyed by timeframe. The base timeframe holds closed candles only; the other timeframes
    end with the candle still forming, as the exchange returns them.
    """

    kind = "strategy"
    registry: ClassVar = {}
    supports_short: ClassVar[bool] = True  # False: SELL signals make no sense for it

    @abstractmethod
    def requirements(self, timeframe: Timeframe) -> list[TimeframeNeed]:
        """Candles needed to scan at `timeframe` (the base timeframe)."""

    @abstractmethod
    def evaluate(
        self, symbol: str, timeframe: Timeframe, frames: dict[str, pd.DataFrame]
    ) -> StrategyResult:
        """Every signal in the window and the state on the last bar."""

    def describe(self, state: dict[str, Any]) -> list[str]:
        """The end state in plain lines, for a one-coin check. Empty by default."""
        return []
