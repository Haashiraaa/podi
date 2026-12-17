"""Binance futures source: candle handling."""
from __future__ import annotations

from collections.abc import Callable

import pandas as pd

from backend.src import scanner


def test_drop_forming_removes_open_candle(candles: Callable[..., pd.DataFrame]) -> None:
    df = candles("30m", 5)
    df.loc[df.index[-1], "ct"] = scanner.now_ms() + 60_000
    assert len(scanner.drop_forming(df)) == 4
