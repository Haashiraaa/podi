"""Momentum v4: runs the strategy bar by bar and returns every signal and the end state.

The order of operations on each bar follows the Pine script, so the signals match it.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from backend.src.schemas import (
    Array,
    BarContext,
    EntryMode,
    Indicators,
    Levels,
    MomentumResult,
    MomentumSeries,
    Regime,
    RegimeSource,
    SettingsDict,
    SignalEvent,
    SignalKind,
    TradeState,
)
from backend.src.strategies.momentum_v4.indicators import (
    htf_regime_series,
    indicators,
    nearest_level,
    pivot_events,
    shift,
)

REG_NAME = {r.value: r.name for r in Regime}
NO_LEVEL = 999.0  # distance reported when there is no support or resistance level


# --------------------------------------------------------------------------------------
# Series computed once
# --------------------------------------------------------------------------------------
def confirmed_regime(raw: Array, confirm_bars: int) -> Array:
    """Chart-timeframe regime that only flips after `confirm_bars` candles agree."""
    n = len(raw)
    out = np.zeros(n, dtype=int)
    run = 1
    for i in range(n):
        if i > 0:
            run = run + 1 if raw[i] == raw[i - 1] else 1
        out[i] = raw[i] if run >= confirm_bars else (out[i - 1] if i > 0 else 0)
    return out


def effective_regime(source: RegimeSource, chart_reg: Array, h_reg: Array) -> Array:
    if source == RegimeSource.HTF:
        return h_reg
    if source == RegimeSource.CHART:
        return chart_reg
    return np.where(chart_reg == h_reg, chart_reg, Regime.TRANSITION)


def squeeze_lock(c: Array, adx: Array, cfg: SettingsDict) -> Array:
    """Bollinger squeeze, locked until a close outside the bands with rising ADX."""
    with np.errstate(divide="ignore", invalid="ignore"):
        cs = pd.Series(c)
        basis = cs.rolling(cfg["bb_len"]).mean()
        dev = cfg["bb_mult"] * cs.rolling(cfg["bb_len"]).std(ddof=0)
        upper = (basis + dev).to_numpy()
        lower = (basis - dev).to_numpy()
        mid = basis.to_numpy()
        bbw = np.where(mid != 0, (upper - lower) / mid, 0.0)
        avg = pd.Series(bbw).rolling(cfg["sq_lookback"]).mean().to_numpy()
        squeeze = bbw < cfg["sq_ratio"] * avg
        release = ((c > upper) | (c < lower)) & (adx > shift(adx, 1))
    out = np.zeros(len(c), dtype=bool)
    lock = False
    for i in range(len(c)):
        lock = False if release[i] else (True if squeeze[i] else lock)
        out[i] = lock
    return out


def entry_triggers(ind: Indicators, mode: EntryMode) -> tuple[Array, Array]:
    """Buy and sell triggers: a pullback to the EMA, a close across it, or either."""
    o, h, lo, c, ema = ind["o"], ind["h"], ind["l"], ind["c"], ind["ema"]
    prev_c, prev_ema = shift(c, 1), shift(ema, 1)
    buy_pb = (lo <= ema) & (c > ema) & (c > o)
    sell_pb = (h >= ema) & (c < ema) & (c < o)
    buy_cl = (c > ema) & (prev_c <= prev_ema)
    sell_cl = (c < ema) & (prev_c >= prev_ema)
    if mode == EntryMode.PULLBACK:
        return buy_pb, sell_pb
    if mode == EntryMode.CLOSE_BEYOND_EMA:
        return buy_cl, sell_cl
    return buy_pb | buy_cl, sell_pb | sell_cl


def trend_filters(ind: Indicators, cfg: SettingsDict) -> tuple[Array, Array, Array]:
    """Bull and bear trend by the SMA, and whether price is too far from the EMA."""
    c, sma, ema, atr = ind["c"], ind["sma"], ind["ema"], ind["atr"]
    slope_ok_up = (not cfg["use_slope"]) | (sma > shift(sma, cfg["slope_bars"]))
    slope_ok_dn = (not cfg["use_slope"]) | (sma < shift(sma, cfg["slope_bars"]))
    bull = (c > sma) & (c - sma >= cfg["min_gap_atr"] * atr) & slope_ok_up
    bear = (c < sma) & (sma - c >= cfg["min_gap_atr"] * atr) & slope_ok_dn
    not_stretched = np.abs(c - ema) <= cfg["max_stretch"] * atr
    return bull, bear, not_stretched


def prepare(
    df30: pd.DataFrame, df4h: pd.DataFrame, df1h: pd.DataFrame, cfg: SettingsDict
) -> MomentumSeries:
    ind = indicators(df30, cfg)
    chart_reg = confirmed_regime(ind["raw"], cfg["confirm_bars"])
    h_reg = htf_regime_series(df30, df4h, cfg)
    h1_reg = htf_regime_series(df30, df1h, cfg)
    buy_trig, sell_trig = entry_triggers(ind, cfg["entry_mode"])
    bull, bear, not_stretched = trend_filters(ind, cfg)
    return MomentumSeries(
        o=ind["o"], h=ind["h"], lo=ind["l"], c=ind["c"], atr=ind["atr"],
        adx=ind["adx"], chop=ind["chop"],
        ot=df30["ot"].to_numpy(), ct=df30["ct"].to_numpy(),
        chart_reg=chart_reg, h_reg=h_reg, h1_reg=h1_reg,
        eff=effective_regime(cfg["regime_source"], chart_reg, h_reg),
        sq_lock=squeeze_lock(ind["c"], ind["adx"], cfg),
        bull=bull, bear=bear, buy_trig=buy_trig, sell_trig=sell_trig,
        not_stretched=not_stretched,
    )


# --------------------------------------------------------------------------------------
# One bar
# --------------------------------------------------------------------------------------
def read_bar(i: int, s: MomentumSeries, levels: Levels, cfg: SettingsDict) -> BarContext:
    """Regime and the nearest 1H support and resistance for bar i."""
    hv, hc, lv, lc = levels
    c, atr = s.c[i], s.atr[i]
    e = int(s.eff[i])
    r1 = nearest_level(hv, hc, s.ct[i], c, True)
    s1 = nearest_level(lv, lc, s.ct[i], c, False)
    return BarContext(
        i=i, e=e, r1=r1, s1=s1,
        dist_r=(r1 - c) / atr if r1 is not None else NO_LEVEL,
        dist_s=(c - s1) / atr if s1 is not None else NO_LEVEL,
        width=(r1 - s1) / atr if (r1 is not None and s1 is not None) else 0.0,
        half=cfg["use_regime"] and e == Regime.TRANSITION and cfg["trans_half_size"],
    )


def base_ok(bar: BarContext, s: MomentumSeries, trade: TradeState, cfg: SettingsDict) -> bool:
    """No blocking trade, cooldown over, no squeeze."""
    sq_ok = (not cfg["use_squeeze"]) or (not s.sq_lock[bar.i])
    last = trade.last_sig if cfg["allow_overlap"] else trade.last_end
    cooldown_ok = bar.i - last > cfg["cooldown_bars"]
    trade_open = trade.direction != 0 and not cfg["allow_overlap"]
    return (not trade_open) and cooldown_ok and sq_ok


def regime_allows(bar: BarContext, s: MomentumSeries, side: int, cfg: SettingsDict) -> bool:
    """The regime points this way (or TRANSITION at half size), and the 1H agrees if required."""
    if not cfg["use_regime"]:
        return True
    if not (bar.e == side or bar.half):
        return False
    if cfg["require_1h"] and bar.e == side:
        return int(s.h1_reg[bar.i]) == side
    return True


def trend_side(bar: BarContext, s: MomentumSeries, ready: bool, cfg: SettingsDict) -> int:
    """1 for a trend buy, -1 for a trend sell, 0 for none."""
    i = bar.i
    buy = bool(ready and s.bull[i] and s.buy_trig[i] and regime_allows(bar, s, 1, cfg))
    sell = bool(ready and s.bear[i] and s.sell_trig[i] and regime_allows(bar, s, -1, cfg))
    if cfg["sr_skip"]:
        buy = buy and not bar.dist_r < cfg["sr_min_dist"]
        sell = sell and not bar.dist_s < cfg["sr_min_dist"]
    return 1 if buy else (-1 if sell else 0)


def range_side(bar: BarContext, s: MomentumSeries, ok: bool, cfg: SettingsDict) -> int:
    """In a RANGE regime with room between the levels: buy near support, sell near resistance."""
    if not (cfg["range_mode"] and cfg["use_regime"] and bar.e == Regime.RANGE and ok):
        return 0
    if bar.width < cfg["range_min_width"] or bar.r1 is None or bar.s1 is None:
        return 0
    i = bar.i
    near = cfg["range_near"] * s.atr[i]
    c, o = s.c[i], s.o[i]
    if abs(s.lo[i] - bar.s1) <= near and c > o and c > bar.s1:
        return 1
    if abs(s.h[i] - bar.r1) <= near and c < o and c < bar.r1:
        return -1
    return 0


def stop_loss(bar: BarContext, s: MomentumSeries, side: int, kind: str, cfg: SettingsDict) -> float:
    atr = s.atr[bar.i]
    if kind == SignalKind.RANGE:
        assert bar.s1 is not None and bar.r1 is not None
        return bar.s1 - cfg["range_sl_buffer"] * atr if side == 1 else bar.r1 + cfg["range_sl_buffer"] * atr
    entry = s.c[bar.i]
    return entry - cfg["sl_mult"] * atr if side == 1 else entry + cfg["sl_mult"] * atr


def open_signal(
    bar: BarContext, s: MomentumSeries, trade: TradeState, side: int, kind: str, cfg: SettingsDict
) -> SignalEvent:
    """Sets the trade's levels for a new signal and returns the signal."""
    entry = s.c[bar.i]
    sl = stop_loss(bar, s, side, kind, cfg)
    risk = abs(entry - sl)
    trade.entry, trade.sl = entry, sl
    trade.tp1 = entry + side * cfg["tp1_r"] * risk
    trade.tp2 = entry + side * cfg["tp2_r"] * risk
    trade.last_sig = bar.i
    return {"i": bar.i, "ot": int(s.ot[bar.i]), "dir": side,
            "entry": entry, "sl": sl, "tp1": trade.tp1, "tp2": trade.tp2,
            "half": bool(bar.half), "kind": kind, "eff": bar.e,
            "h_reg": int(s.h_reg[bar.i]), "h1_reg": int(s.h1_reg[bar.i]),
            "width": bar.width, "dist_r": bar.dist_r, "dist_s": bar.dist_s}


def signal_for(bar: BarContext, s: MomentumSeries, trade: TradeState, cfg: SettingsDict) -> SignalEvent | None:
    """The signal on this bar, if any: a trend signal first, else a range signal."""
    ok = base_ok(bar, s, trade, cfg)
    side = trend_side(bar, s, ok and bool(s.not_stretched[bar.i]), cfg)
    if side:
        return open_signal(bar, s, trade, side, SignalKind.TREND.value, cfg)
    side = range_side(bar, s, ok, cfg)
    if side:
        return open_signal(bar, s, trade, side, SignalKind.RANGE.value, cfg)
    return None


def advance(trade: TradeState, s: MomentumSeries, i: int, side: int) -> None:
    """Ends the running trade at its stop or TP2, then switches to a new signal's side."""
    hi, lo = s.h[i], s.lo[i]
    ended = (trade.direction == 1 and (lo <= trade.sl or hi >= trade.tp2)) or \
            (trade.direction == -1 and (hi >= trade.sl or lo <= trade.tp2))
    if ended:
        trade.last_end = i
    trade.direction = side if side else (0 if ended else trade.direction)


# --------------------------------------------------------------------------------------
# The whole window
# --------------------------------------------------------------------------------------
def summary(
    s: MomentumSeries, trade: TradeState, events: list[SignalEvent], dist: tuple[float, float], cfg: SettingsDict
) -> MomentumResult:
    atr_now = s.atr[-1]
    if trade.direction != 0 and not math.isnan(atr_now):
        trade_dist = (s.c[-1] - trade.entry) / atr_now * trade.direction
    else:
        trade_dist = 0.0
    adx_now = s.adx[-1]
    return {
        "events": events,
        "n": len(s.c),
        "eff_reg": int(s.eff[-1]), "chart_reg": int(s.chart_reg[-1]),
        "htf_reg": int(s.h_reg[-1]), "h1_reg": int(s.h1_reg[-1]),
        "adx": float(adx_now) if not math.isnan(adx_now) else math.nan,
        "chop": float(s.chop[-1]),
        "squeeze_lock": bool(s.sq_lock[-1]),
        "dist_r": dist[0], "dist_s": dist[1],
        "trade_dir": trade.direction, "trade_dist": trade_dist,
        "in_zone": trade.direction != 0 and trade_dist <= cfg["zone_atr"],
    }


def analyze(
    df30: pd.DataFrame, df4h: pd.DataFrame, df1h: pd.DataFrame, cfg: SettingsDict
) -> MomentumResult:
    """Runs the strategy over the base-timeframe window. Returns every signal and the end state."""
    s = prepare(df30, df4h, df1h, cfg)
    levels = pivot_events(df1h, cfg["sr_left"], cfg["sr_right"])
    trade = TradeState()
    events: list[SignalEvent] = []
    dist = (NO_LEVEL, NO_LEVEL)
    for i in range(len(s.c)):
        if math.isnan(s.atr[i]):
            continue
        bar = read_bar(i, s, levels, cfg)
        dist = (bar.dist_r, bar.dist_s)
        event = signal_for(bar, s, trade, cfg)
        if event:
            events.append(event)
        advance(trade, s, i, event["dir"] if event else 0)
    return summary(s, trade, events, dist, cfg)
