"""Candle cache and frame loading."""

from __future__ import annotations

from collections.abc import Callable

import pandas as pd

from backend.src.engine.candles import CandleCache, load_frames
from backend.src.schemas import Market, MarketType, Timeframe, TimeframeNeed
from backend.src.sources.base import DataSource, now_ms


class Counting(DataSource):
    name = "test_counting"
    market_type = MarketType.SPOT
    calls: list[str]
    frame: pd.DataFrame

    def list_markets(self) -> list[Market]:
        return []

    def fetch_candles(self, symbol: str, timeframe: Timeframe, limit: int) -> pd.DataFrame:
        self.calls.append(timeframe)
        return self.frame.copy()


def source(frame: pd.DataFrame) -> Counting:
    src = Counting()
    src.calls, src.frame = [], frame
    return src


def test_cache_reuses_until_the_last_candle_closes(candles: Callable[..., pd.DataFrame]) -> None:
    df = candles("4h", 10)
    df.loc[df.index[-1], "ct"] = now_ms() + 3_600_000
    src = source(df)
    cache = CandleCache(src)
    cache.get("X", TimeframeNeed("4h", 10))
    cache.get("X", TimeframeNeed("4h", 10))
    assert src.calls == ["4h"]


def test_cache_refetches_after_the_close(candles: Callable[..., pd.DataFrame]) -> None:
    src = source(candles("4h", 10))  # every candle already closed
    cache = CandleCache(src)
    cache.get("X", TimeframeNeed("4h", 10))
    cache.get("X", TimeframeNeed("4h", 10))
    assert src.calls == ["4h", "4h"]


def test_base_timeframe_is_fresh_and_closed_only(candles: Callable[..., pd.DataFrame]) -> None:
    df = candles("30m", 10)
    df.loc[df.index[-1], "ct"] = now_ms() + 60_000
    src = source(df)
    frames = load_frames(CandleCache(src), "X", "30m", [TimeframeNeed("30m", 10), TimeframeNeed("4h", 10)])
    assert len(frames["30m"]) == 9
    assert len(frames["4h"]) == 10  # higher timeframes keep the forming candle
