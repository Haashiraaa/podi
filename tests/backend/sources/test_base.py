"""Helpers every data source shares."""

from __future__ import annotations

from collections.abc import Callable

import pandas as pd

from backend.src.sources.base import decimals_from_tick, drop_forming, now_ms


def test_drop_forming_removes_the_open_candle(candles: Callable[..., pd.DataFrame]) -> None:
    df = candles("30m", 5)
    df.loc[df.index[-1], "ct"] = now_ms() + 60_000
    assert len(drop_forming(df)) == 4


def test_drop_forming_at_a_given_time(candles: Callable[..., pd.DataFrame]) -> None:
    df = candles("30m", 5)
    assert len(drop_forming(df, now=int(df["ct"].iloc[1]))) == 2


def test_decimals_from_tick() -> None:
    assert decimals_from_tick("0.0010") == 3
    assert decimals_from_tick("1") == 0
