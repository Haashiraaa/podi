"""What every strategy plug-in looks like."""

from __future__ import annotations

from abc import abstractmethod
from typing import ClassVar

import pandas as pd

from backend.src.plugins import Plugin
from backend.src.schemas import StrategyResult, Timeframe, TimeframeNeed


class Strategy(Plugin):
    """Turns candles into signals in the shared format.

    The engine asks `requirements()` which candles to fetch, then passes them to `evaluate()`
    keyed by timeframe, closed candles only.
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
