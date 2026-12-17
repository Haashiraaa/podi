"""Indicators for Momentum v4, computed the way Pine does (Wilder RMA, EMA seeded with an SMA),
plus the swing points used for support and resistance."""
from __future__ import annotations

import numpy as np
import pandas as pd

from backend.src.schemas import Array, Indicators, Levels, SettingsDict


def shift(x: Array, k: int) -> Array:
    out = np.full(len(x), np.nan)
    if k < len(x):
        out[k:] = x[: len(x) - k]
    return out


def rma(x: Array, n: int) -> Array:
    x = np.asarray(x, dtype=float)
    out = np.full(len(x), np.nan)
    valid = np.where(~np.isnan(x))[0]
    if len(valid) == 0 or len(x) - valid[0] < n:
        return out
    start = valid[0] + n - 1
    out[start] = x[valid[0]: start + 1].mean()
    for i in range(start + 1, len(x)):
        out[i] = out[i - 1] + (x[i] - out[i - 1]) / n
    return out


def ema_pine(x: Array, n: int) -> Array:
    x = np.asarray(x, dtype=float)
    out = np.full(len(x), np.nan)
    if len(x) < n:
        return out
    a = 2.0 / (n + 1)
    out[n - 1] = x[:n].mean()
    for i in range(n, len(x)):
        out[i] = a * x[i] + (1 - a) * out[i - 1]
    return out


def true_range(h: Array, lo: Array, c: Array) -> Array:
    prev_c = np.concatenate(([c[0]], c[:-1]))
    tr = np.maximum(h - lo, np.maximum(np.abs(h - prev_c), np.abs(lo - prev_c)))
    tr[0] = h[0] - lo[0]
    return tr


def adx_series(h: Array, lo: Array, tr: Array, n: int, smooth: int) -> Array:
    """Wilder ADX over n bars, optionally smoothed with an SMA."""
    with np.errstate(divide="ignore", invalid="ignore"):
        up = np.concatenate(([0.0], np.diff(h)))
        dn = np.concatenate(([0.0], -np.diff(lo)))
        pdm = np.where((up > dn) & (up > 0), up, 0.0)
        mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
        trr = rma(tr, n)
        pdi = 100 * rma(pdm, n) / trr
        mdi = 100 * rma(mdm, n) / trr
        s = pdi + mdi
        dx = np.abs(pdi - mdi) / np.where(s == 0, 1.0, s)
        adx = 100 * rma(dx, n)
    if smooth > 1:
        adx = pd.Series(adx).rolling(smooth).mean().to_numpy()
    return adx


def choppiness(h: Array, lo: Array, tr: Array, n: int) -> Array:
    """Choppiness Index: near 100 when price goes nowhere, near 0 in a clean trend."""
    with np.errstate(divide="ignore", invalid="ignore"):
        trsum = pd.Series(tr).rolling(n).sum().to_numpy()
        hh = pd.Series(h).rolling(n).max().to_numpy()
        ll = pd.Series(lo).rolling(n).min().to_numpy()
        rng = hh - ll
        return np.where(rng > 0, 100 * np.log10(trsum / rng) / np.log10(n), 50.0)


def tangled_with(c: Array, sma: Array, bars: int, crossings: int) -> Array:
    """True where price crossed the SMA at least `crossings` times in the last `bars` candles."""
    above = c > sma
    above_prev = np.concatenate(([False], above[:-1]))
    cross = (above != above_prev).astype(float)
    return pd.Series(cross).rolling(bars).sum().to_numpy() >= crossings


def raw_regime(
    c: Array, sma: Array, atr: Array, adx: Array, chop: Array, cfg: SettingsDict
) -> Array:
    """0 RANGE, 1 UP, -1 DOWN, 2 TRANSITION, before any confirmation. RANGE wins."""
    with np.errstate(divide="ignore", invalid="ignore"):
        tangled = tangled_with(c, sma, cfg["tangle_bars"], cfg["tangle_cross"])
        slope_delta = sma - shift(sma, cfg["reg_slope"])
        slope_up = slope_delta > cfg["flat_slope_atr"] * atr
        slope_dn = slope_delta < -cfg["flat_slope_atr"] * atr
        is_range = (adx < cfg["adx_range"]) | (chop > cfg["chop_high"]) | tangled
        is_up = (c > sma) & slope_up & (adx >= cfg["adx_trend"])
        is_dn = (c < sma) & slope_dn & (adx >= cfg["adx_trend"])
    return np.where(is_range, 0, np.where(is_up, 1, np.where(is_dn, -1, 2)))


def indicators(df: pd.DataFrame, cfg: SettingsDict) -> Indicators:
    """Series for one timeframe: ATR, SMA, EMA, ADX, Choppiness and the raw regime."""
    o = df["open"].to_numpy(float)
    h = df["high"].to_numpy(float)
    lo = df["low"].to_numpy(float)
    c = df["close"].to_numpy(float)
    tr = true_range(h, lo, c)
    atr = rma(tr, cfg["atr_len"])
    sma = pd.Series(c).rolling(cfg["sma_len"]).mean().to_numpy()
    adx = adx_series(h, lo, tr, cfg["reg_adx_len"], cfg["reg_adx_smooth"])
    chop = choppiness(h, lo, tr, cfg["chop_len"])
    return {"o": o, "h": h, "l": lo, "c": c, "atr": atr, "sma": sma,
            "ema": ema_pine(c, cfg["ema_len"]), "adx": adx, "chop": chop,
            "raw": raw_regime(c, sma, atr, adx, chop, cfg)}


def htf_regime_series(df30: pd.DataFrame, dfh: pd.DataFrame, cfg: SettingsDict) -> Array:
    """Regime of the PREVIOUS closed higher-timeframe candle, mapped onto every 30m candle.
    Same as the Pine request.security(..., rawReg[1], lookahead_on): no look-ahead."""
    ind = indicators(dfh, cfg)
    prev = shift(ind["raw"].astype(float), 1)
    left = pd.DataFrame({"ot": df30["ot"].to_numpy()})
    right = pd.DataFrame({"ot": dfh["ot"].to_numpy(), "h": prev})
    merged = pd.merge_asof(left, right, on="ot")
    return merged["h"].fillna(2).to_numpy().astype(int)


def pivot_events(df: pd.DataFrame, left: int, right: int) -> Levels:
    """Swing highs and lows, each with the close time of the candle that confirms it."""
    h = df["high"].to_numpy(float)
    lo = df["low"].to_numpy(float)
    ct = df["ct"].to_numpy()
    hv, hc, lv, lc = [], [], [], []
    for i in range(left, len(h) - right):
        if h[i] == h[i - left: i + right + 1].max():
            hv.append(h[i])
            hc.append(ct[i + right])
        if lo[i] == lo[i - left: i + right + 1].min():
            lv.append(lo[i])
            lc.append(ct[i + right])
    return np.array(hv), np.array(hc), np.array(lv), np.array(lc)


def nearest_level(vals: Array, conf: Array, t: int, close: float, above: bool) -> float | None:
    """Nearest of the last 6 confirmed swing points above (or below) the close, as known at time t."""
    if len(vals) == 0:
        return None
    k = int(np.searchsorted(conf, t, side="right"))
    recent = vals[max(0, k - 6): k]
    if above:
        cand = [v for v in recent if v > close]
        return min(cand) if cand else None
    cand = [v for v in recent if v < close]
    return max(cand) if cand else None
