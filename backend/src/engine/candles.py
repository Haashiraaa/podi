"""Candles for one scan: the base timeframe fresh each time, higher timeframes cached."""

from __future__ import annotations

import threading

import pandas as pd

from backend.src.schemas import Timeframe, TimeframeNeed
from backend.src.sources.base import DataSource, drop_forming, now_ms


class CandleCache:
    """Higher-timeframe candles only change when a new candle opens, so reuse them until then."""

    def __init__(self, source: DataSource) -> None:
        self.source = source
        self.data: dict[tuple[str, Timeframe], pd.DataFrame] = {}
        self.lock = threading.Lock()

    def get(self, symbol: str, need: TimeframeNeed) -> pd.DataFrame:
        key = (symbol, need.timeframe)
        with self.lock:
            hit = self.data.get(key)
        if hit is not None and len(hit) and now_ms() < int(hit["ct"].iloc[-1]):
            return hit
        df = self.source.fetch_candles(symbol, need.timeframe, need.bars)
        with self.lock:
            self.data[key] = df
        return df


def load_frames(
    cache: CandleCache, symbol: str, base: Timeframe, needs: list[TimeframeNeed]
) -> dict[str, pd.DataFrame]:
    """Every timeframe a strategy needs. The base one is fetched fresh, closed candles only."""
    frames: dict[str, pd.DataFrame] = {}
    for need in needs:
        if need.timeframe == base:
            frames[base] = drop_forming(cache.source.fetch_candles(symbol, base, need.bars))
        else:
            frames[need.timeframe] = cache.get(symbol, need)
    return frames
