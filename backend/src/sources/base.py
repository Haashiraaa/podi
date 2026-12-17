"""What every data source plug-in looks like."""

from __future__ import annotations

from abc import abstractmethod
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
        """The last `limit` closed candles: columns ot, open, high, low, close, ct."""
