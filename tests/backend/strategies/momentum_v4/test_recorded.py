"""Replays real Binance candles saved by scripts/save_fixtures.py through the strategy.

Each file holds the candles and the signals the original scanner gave on them. If a single
signal, price or end state changes, this test fails. It skips when no files are saved yet.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from backend.src.strategies import momentum_v4

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "candles"
FILES = sorted(FIXTURES.glob("*.json"))
COLUMNS = ["ot", "open", "high", "low", "close", "ct"]


def frame(rows: list[list[float]]) -> pd.DataFrame:
    df = pd.DataFrame(rows, columns=COLUMNS)
    df["ot"] = df["ot"].astype("int64")
    df["ct"] = df["ct"].astype("int64")
    return df


def same(a: Any, b: Any) -> bool:  # noqa: ANN401  (compares any JSON-like value)
    """Equal, treating NaN as None and allowing float rounding in the last bits."""
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b, strict=True))
    item = getattr(a, "item", None)
    if callable(item):
        a = item()
    if isinstance(a, float) and math.isnan(a):
        a = None
    if isinstance(a, float) and isinstance(b, float):
        return math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-12)
    return a == b


@pytest.mark.skipif(not FILES, reason="no recorded candles yet: run python -m scripts.save_fixtures")
@pytest.mark.parametrize("path", FILES, ids=[p.stem for p in FILES])
def test_recorded_signals_do_not_change(path: Path) -> None:
    data = json.loads(path.read_text())
    candles = data["candles"]
    result = momentum_v4.analyze(frame(candles["base"]), frame(candles["regime"]),
                             frame(candles["sr"]), dict(momentum_v4.DEFAULTS))
    expected = data["expected"]
    assert same(result["events"], expected["events"]), "signals changed"
    assert same(result, expected), "end state changed"
