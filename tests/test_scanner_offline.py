"""Offline checks of the original scanner on generated candles.

These guard the reference scanner while it is being split into plug-ins. They need no
network: candles are built from a seeded random walk.
"""

import math

import numpy as np
import pandas as pd
import pytest

import scanner

MS = {"30m": 1_800_000, "1h": 3_600_000, "4h": 14_400_000}


def make_candles(interval, n, seed, drift):
    """A seeded random walk with a trend, in the same columns fetch_klines returns."""
    rng = np.random.default_rng(seed)
    step = MS[interval]
    start = 1_700_000_000_000 - (1_700_000_000_000 % step)
    rets = drift + rng.normal(0, 0.004, n)
    close = 100 * np.exp(np.cumsum(rets))
    open_ = np.concatenate(([close[0]], close[:-1]))
    spread = np.abs(rng.normal(0, 0.003, n)) * close
    high = np.maximum(open_, close) + spread
    low = np.minimum(open_, close) - spread
    ot = start + step * np.arange(n, dtype="int64")
    return pd.DataFrame({"ot": ot, "open": open_, "high": high, "low": low,
                         "close": close, "ct": ot + step - 1})


@pytest.fixture(params=[(1, 0.0006), (2, -0.0006), (3, 0.0)], ids=["up", "down", "flat"])
def frames(request):
    seed, drift = request.param
    df30 = make_candles("30m", 300, seed, drift)
    df1h = make_candles("1h", 300, seed + 10, drift * 2)
    df4h = make_candles("4h", 200, seed + 20, drift * 8)
    # line the higher timeframes up so they end where the 30m window ends
    end = int(df30["ot"].iloc[-1])
    for df, step in ((df1h, MS["1h"]), (df4h, MS["4h"])):
        shift = end - int(df["ot"].iloc[-1])
        shift -= shift % step
        df["ot"] += shift
        df["ct"] += shift
    return df30, df4h, df1h


def test_analyze_runs_and_reports_state(frames):
    df30, df4h, df1h = frames
    res = scanner.analyze(df30, df4h, df1h, dict(scanner.CFG))
    assert res["n"] == len(df30)
    for key in ("eff_reg", "chart_reg", "htf_reg", "h1_reg"):
        assert res[key] in scanner.REG_NAME
    assert isinstance(res["squeeze_lock"], bool)


def test_signal_levels_follow_risk_rules(frames):
    df30, df4h, df1h = frames
    cfg = dict(scanner.CFG)
    res = scanner.analyze(df30, df4h, df1h, cfg)
    assert res["events"], "the generated candles should produce at least one signal"
    for ev in res["events"]:
        risk = abs(ev["entry"] - ev["sl"])
        assert risk > 0
        sign = ev["dir"]
        assert math.isclose(ev["tp1"], ev["entry"] + sign * cfg["tp1_r"] * risk, rel_tol=1e-9)
        assert math.isclose(ev["tp2"], ev["entry"] + sign * cfg["tp2_r"] * risk, rel_tol=1e-9)
        assert (ev["sl"] < ev["entry"]) if sign == 1 else (ev["sl"] > ev["entry"])
        assert ev["kind"] in ("trend", "range")


def test_analyze_is_deterministic(frames):
    df30, df4h, df1h = frames
    a = scanner.analyze(df30, df4h, df1h, dict(scanner.CFG))
    b = scanner.analyze(df30, df4h, df1h, dict(scanner.CFG))
    assert a["events"] == b["events"]


def test_drop_forming_removes_open_candle():
    df = make_candles("30m", 5, 0, 0.0)
    df.loc[df.index[-1], "ct"] = scanner.now_ms() + 60_000
    assert len(scanner.drop_forming(df)) == 4


def test_decimals_from_tick():
    assert scanner.decimals_from_tick("0.0010") == 3
    assert scanner.decimals_from_tick("1") == 0
