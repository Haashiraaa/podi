"""What every data source plug-in looks like."""

from __future__ import annotations

import time
from abc import abstractmethod
from decimal import Decimal
from typing import ClassVar

import pandas as pd

from backend.src.plugins import Plugin
from backend.src.schemas import Market, MarketType, Timeframe


class DataSource(Plugin):
    """Markets and candles from one exchange and market type (spot or futures)."""

    kind = "data source"
    registry: ClassVar = {}
    market_type: ClassVar[MarketType]

    @property
    def supports_short(self) -> bool:
        return self.market_type == MarketType.FUTURES

    @abstractmethod
    def list_markets(self) -> list[Market]:
        """Every tradable market, with its 24h volume, range and age."""

    @abstractmethod
    def fetch_candles(self, symbol: str, timeframe: Timeframe, limit: int) -> pd.DataFrame:
        """The last `limit` candles, oldest first: columns ot, open, high, low, close, ct (ms).

        The last one may still be forming; `drop_forming()` removes it where that matters.
        """


def now_ms() -> int:
    return int(time.time() * 1000)


def drop_forming(df: pd.DataFrame, now: int | None = None) -> pd.DataFrame:
    """Only the candles that have closed by `now` (default: this moment)."""
    cutoff = now_ms() if now is None else now
    return df[df["ct"] <= cutoff].reset_index(drop=True)


def decimals_from_tick(tick: str) -> int:
    """Price decimals a market shows: 0.0010 -> 3, 1 -> 0."""
    exponent = Decimal(tick).normalize().as_tuple().exponent
    return max(0, -int(exponent))
