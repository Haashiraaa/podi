#!/usr/bin/env python3
"""
Momentum Strategy scanner: Binance USDT-M futures -> Telegram.

Python port of the TradingView "Momentum Strategy v4" indicator:
  - SMA 50 trend + EMA 9 pullback entries
  - market regime filter (ADX, Choppiness, SMA slope, 4H regime, confirmation candles)
  - 1H trend must agree with the 4H regime (switchable)
  - range signals near support / resistance when the two levels are far enough apart (on by default)
  - Bollinger squeeze block
  - ATR based stop loss, TP1 and TP2
  - every signal says whether it was given in a Trend or a Ranging market

Data comes from Binance. Each message also says whether the coin is listed on MEXC futures.

How it runs:
  every candle close (default 30m) it pulls the latest candles for the coins that pass the
  volume and activity filters, computes the signal on the last CLOSED candle,
  and sends any new signal to Telegram.

Usage examples:
  python scanner.py --list-universe              # how many coins pass each volume filter
  python scanner.py --check SOLUSDT              # print recent signals for one coin (compare with your chart)
  python scanner.py --once --dry-run --top 50    # one scan, print instead of sending
  python scanner.py                              # run forever (needs TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID)

All strategy settings are in CFG below and mirror the Pine inputs.
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import numpy as np
import pandas as pd
import requests

from backend.src.strategies.momentum_v4 import DEFAULTS as MOMENTUM_V4_DEFAULTS
from backend.src.strategies.momentum_v4 import REG_NAME, analyze

# --------------------------------------------------------------------------------------
# Settings (names follow the Pine inputs)
# --------------------------------------------------------------------------------------
CFG = {
    # which coins to watch (all of these must pass)
    "timeframe": os.getenv("TIMEFRAME", "30m"),      # 15m or 30m
    "min_quote_volume": float(os.getenv("MIN_VOLUME", "10000000")),  # 24h volume in USDT
    "min_range_pct": float(os.getenv("MIN_RANGE_PCT", "1.0")),       # 24h high-low as % of price (activity)
    "min_listing_days": 20,                          # new listings have too little history for the 4H regime
    "top_n": int(os.getenv("TOP_N", "400")),         # cap after filtering, biggest volume first. 0 = no cap
    "min_bars": 250,                                 # skip coins with fewer closed candles than this
    "exclude": [],                                   # e.g. ["BTCDOMUSDT"]
    **MOMENTUM_V4_DEFAULTS,
    # message
    "include_context": True,                         # adds a line with the distance to the next levels
    "mexc_tag": True,                                # adds a line saying whether the coin is on MEXC futures
}

INTERVAL_MS = {"15m": 900_000, "30m": 1_800_000, "1h": 3_600_000, "4h": 14_400_000}
BASE_URL = "https://fapi.binance.com"
MEXC_URL = "https://contract.mexc.com/api/v1/contract/detail"
SCAN_DELAY_S = 6                                     # wait after the candle closes before scanning
STATE_FILE = os.getenv("STATE_FILE", "sent_signals.json")
CACHE_BARS = {"30m": 300, "15m": 300, "1h": 300, "4h": 200}

log = logging.getLogger("scanner")


# --------------------------------------------------------------------------------------
# Binance access with a simple request pacer
# --------------------------------------------------------------------------------------
class Api:
    def __init__(self, min_interval=0.12):
        self.min_interval = min_interval
        self.lock = threading.Lock()
        self.next_slot = 0.0
        self.session = requests.Session()

    def _pace(self):
        with self.lock:
            now = time.time()
            slot = max(now, self.next_slot)
            self.next_slot = slot + self.min_interval
        delay = slot - now
        if delay > 0:
            time.sleep(delay)

    def get(self, path, params=None, retries=4):
        last_err = None
        for attempt in range(retries):
            self._pace()
            try:
                r = self.session.get(BASE_URL + path, params=params, timeout=15)
            except requests.RequestException as e:
                last_err = e
                time.sleep(1.5 * (attempt + 1))
                continue
            used = int(r.headers.get("X-MBX-USED-WEIGHT-1M", 0) or 0)
            if used > 2000:                          # limit is 2400 per minute per IP
                with self.lock:
                    self.next_slot = max(self.next_slot, time.time() + 15)
            if r.status_code == 200:
                return r.json()
            if r.status_code in (418, 429):
                wait = int(r.headers.get("Retry-After", 60))
                log.warning("Rate limited (%s). Sleeping %ss", r.status_code, wait)
                with self.lock:
                    self.next_slot = max(self.next_slot, time.time() + wait)
                continue
            if r.status_code == 451:
                raise RuntimeError("Binance refused this server's location (HTTP 451). "
                                   "Use a VPS in a different country, for example in Europe.")
            last_err = RuntimeError(f"{path} -> HTTP {r.status_code}: {r.text[:200]}")
            time.sleep(1.5 * (attempt + 1))
        raise RuntimeError(f"request failed: {last_err}")


def now_ms():
    return int(time.time() * 1000)


def fetch_klines(api, symbol, interval, limit):
    rows = api.get("/fapi/v1/klines", {"symbol": symbol, "interval": interval, "limit": limit})
    df = pd.DataFrame(rows).iloc[:, :7].copy()
    df.columns = ["ot", "open", "high", "low", "close", "volume", "ct"]
    for col in ("open", "high", "low", "close"):
        df[col] = df[col].astype(float)
    df["ot"] = df["ot"].astype("int64")
    df["ct"] = df["ct"].astype("int64")
    return df.drop(columns=["volume"])


def drop_forming(df):
    """Remove the candle that has not closed yet."""
    return df[df["ct"] <= now_ms()].reset_index(drop=True)


class HtfCache:
    """Higher timeframe candles only change when a new candle opens, so reuse them until then."""

    def __init__(self):
        self.data = {}

    def get(self, api, symbol, interval):
        key = (symbol, interval)
        hit = self.data.get(key)
        if hit is not None and now_ms() < int(hit["ct"].iloc[-1]):
            return hit
        df = fetch_klines(api, symbol, interval, CACHE_BARS[interval])
        self.data[key] = df
        return df


# --------------------------------------------------------------------------------------
# Coin selection and MEXC listing
# --------------------------------------------------------------------------------------
def fetch_market(api, cfg):
    """All trading USDT perpetuals with 24h volume and activity. Returns (rows, tick sizes)."""
    info = api.get("/fapi/v1/exchangeInfo")
    ticks, ages = {}, {}
    now = now_ms()
    for s in info["symbols"]:
        if s.get("contractType") != "PERPETUAL" or s.get("quoteAsset") != "USDT":
            continue
        if s.get("status") != "TRADING" or s["symbol"] in cfg["exclude"]:
            continue
        ticks[s["symbol"]] = next((f["tickSize"] for f in s["filters"] if f["filterType"] == "PRICE_FILTER"), "0.0001")
        ages[s["symbol"]] = (now - int(s.get("onboardDate", 0) or 0)) / 86_400_000
    rows = []
    for t in api.get("/fapi/v1/ticker/24hr"):
        sym = t["symbol"]
        if sym not in ticks:
            continue
        last = float(t["lastPrice"])
        rng = (float(t["highPrice"]) - float(t["lowPrice"])) / last * 100 if last else 0.0
        rows.append({"symbol": sym, "volume": float(t["quoteVolume"]), "range_pct": rng, "age_days": ages[sym]})
    return rows, ticks


def select_symbols(rows, cfg):
    ok = [r for r in rows
          if r["volume"] >= cfg["min_quote_volume"]
          and r["range_pct"] >= cfg["min_range_pct"]
          and r["age_days"] >= cfg["min_listing_days"]]
    ok.sort(key=lambda r: -r["volume"])
    if cfg["top_n"] > 0:
        ok = ok[: cfg["top_n"]]
    return [r["symbol"] for r in ok]


def load_universe(api, cfg):
    rows, ticks = fetch_market(api, cfg)
    return select_symbols(rows, cfg), ticks


def load_mexc():
    """Set of MEXC futures symbols such as BTC_USDT, or None if the list could not be loaded."""
    try:
        r = requests.get(MEXC_URL, timeout=15)
        data = r.json().get("data", [])
        if isinstance(data, dict):
            data = [data]
        listed = {d["symbol"] for d in data if "symbol" in d}
        return listed or None
    except Exception as e:
        log.warning("Could not load the MEXC list: %s", type(e).__name__)
        return None


def on_mexc(sym, listed):
    if listed is None:
        return None
    base = sym[:-4] if sym.endswith("USDT") else sym
    candidates = {base, re.sub(r"^(1000000|100000|10000|1000|1M)", "", base)}
    return any(f"{b}_USDT" in listed for b in candidates)


def decimals_from_tick(tick):
    exp = Decimal(tick).normalize().as_tuple().exponent
    return max(0, -exp)


# --------------------------------------------------------------------------------------
# Strategy: moved to backend/src/strategies/momentum_v4/
# --------------------------------------------------------------------------------------

# --------------------------------------------------------------------------------------
# Messages and Telegram
# --------------------------------------------------------------------------------------
def condition_text(ev):
    if ev["kind"] == "range":
        return f"Ranging (4H {REG_NAME[ev['h_reg']]}, range width {ev['width']:.1f} ATR)"
    if ev["half"]:
        return f"Transition, half size (4H {REG_NAME[ev['h_reg']]}, 1H {REG_NAME[ev['h1_reg']]})"
    return f"Trend (4H {REG_NAME[ev['h_reg']]}, 1H {REG_NAME[ev['h1_reg']]})"


def build_message(sym, tf, ev, dec, cfg, mexc_listed):
    f = lambda x: f"{x:.{dec}f}"
    side = "LONG" if ev["dir"] == 1 else "SHORT"
    lines = [f"{sym} {side} {tf}",
             f"Condition: {condition_text(ev)}",
             f"Entry {f(ev['entry'])}",
             f"SL {f(ev['sl'])}",
             f"TP1 {f(ev['tp1'])}",
             f"TP2 {f(ev['tp2'])}"]
    if cfg["include_context"]:
        r = f"{ev['dist_r']:.1f} ATR" if ev["dist_r"] < 999 else "none"
        s = f"{ev['dist_s']:.1f} ATR" if ev["dist_s"] < 999 else "none"
        lines.append(f"Next resistance {r} | next support {s}")
    if cfg["mexc_tag"]:
        listed = on_mexc(sym, mexc_listed)
        if listed is not None:
            lines.append("MEXC: yes" if listed else "MEXC: not listed (Binance only)")
    return "\n".join(lines)


def tg_send(token, chat_id, text):
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    for _ in range(5):
        try:
            r = requests.post(url, json={"chat_id": chat_id, "text": text}, timeout=20)
        except requests.RequestException as e:
            log.error("Telegram network error: %s", type(e).__name__)
            time.sleep(3)
            continue
        if r.status_code == 200:
            return True
        if r.status_code == 429:
            time.sleep(int(r.json().get("parameters", {}).get("retry_after", 5)) + 1)
            continue
        log.error("Telegram error %s: %s", r.status_code, r.text[:200])
        time.sleep(2)
    return False


def load_state():
    try:
        with open(STATE_FILE) as fh:
            return json.load(fh)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_state(state):
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(state, fh)
    os.replace(tmp, STATE_FILE)


# --------------------------------------------------------------------------------------
# Scanning
# --------------------------------------------------------------------------------------
def process_symbol(sym, api, cache, cfg):
    tf = cfg["timeframe"]
    df30 = drop_forming(fetch_klines(api, sym, tf, CACHE_BARS[tf]))
    if len(df30) < cfg["min_bars"]:
        return None
    df4 = cache.get(api, sym, cfg["regime_tf"])
    df1 = cache.get(api, sym, cfg["sr_tf"])
    return analyze(df30, df4, df1, cfg)


def scan(api, cache, symbols, ticks, cfg, state, dry_run, token, chat_id, mexc_listed):
    t0 = time.time()
    tf = cfg["timeframe"]
    found, failed, skipped = [], 0, 0

    def work(sym):
        try:
            return sym, process_symbol(sym, api, cache, cfg)
        except Exception as e:                       # one bad coin must not stop the scan
            log.warning("%s failed: %s", sym, e)
            return sym, "error"

    with ThreadPoolExecutor(max_workers=6) as pool:
        for sym, res in pool.map(work, symbols):
            if res == "error":
                failed += 1
            elif res is None:
                skipped += 1
            elif res["events"] and res["events"][-1]["i"] == res["n"] - 1:
                ev = res["events"][-1]
                if state.get(sym) != ev["ot"]:
                    found.append((sym, ev))

    for sym, ev in found:
        msg = build_message(sym, tf, ev, decimals_from_tick(ticks.get(sym, "0.0001")), cfg, mexc_listed)
        if dry_run:
            print("\n" + msg)
            ok = True
        else:
            ok = tg_send(token, chat_id, msg)
            time.sleep(1.1)                          # stay under Telegram's per-chat limits
        if ok:
            state[sym] = ev["ot"]
    if found and not dry_run:
        save_state(state)
    log.info("scan done in %.0fs: %d coins, %d new signals, %d failed, %d skipped",
             time.time() - t0, len(symbols), len(found), failed, skipped)


def run_check(api, sym, ticks, cfg, mexc_listed, bars=150):
    cache = HtfCache()
    res = process_symbol(sym, api, cache, cfg)
    if res is None:
        print("Not enough history for", sym)
        return
    dec = decimals_from_tick(ticks.get(sym, "0.0001"))
    print(f"{sym} {cfg['timeframe']}: signals in the last {bars} candles (times are UTC)")
    for ev in res["events"]:
        if ev["i"] >= res["n"] - bars:
            t = pd.to_datetime(ev["ot"], unit="ms").strftime("%Y-%m-%d %H:%M")
            print(f"  {t}  {'LONG ' if ev['dir'] == 1 else 'SHORT'}  entry {ev['entry']:.{dec}f}  "
                  f"SL {ev['sl']:.{dec}f}  TP1 {ev['tp1']:.{dec}f}  TP2 {ev['tp2']:.{dec}f}  [{condition_text(ev)}]")
    print(f"Now: regime {REG_NAME[res['eff_reg']]} (4H {REG_NAME[res['htf_reg']]}, 1H {REG_NAME[res['h1_reg']]}, "
          f"chart {REG_NAME[res['chart_reg']]}), ADX {res['adx']:.1f}, CHOP {res['chop']:.1f}, "
          f"squeeze lock {res['squeeze_lock']}, next resistance {res['dist_r']:.1f} ATR, next support {res['dist_s']:.1f} ATR")
    if res["trade_dir"]:
        print(f"Last signal still open: {'LONG' if res['trade_dir'] == 1 else 'SHORT'}, "
              f"{res['trade_dist']:.1f} ATR from entry, {'IN ZONE' if res['in_zone'] else 'late'}")
    listed = on_mexc(sym, mexc_listed)
    if listed is not None:
        print("MEXC:", "listed" if listed else "not listed")


def list_universe(api, cfg, mexc_listed):
    rows, ticks = fetch_market(api, cfg)
    aged = [r for r in rows if r["age_days"] >= cfg["min_listing_days"]]
    print(f"USDT perpetuals trading on Binance futures: {len(rows)} ({len(aged)} listed at least {cfg['min_listing_days']} days)")
    print("Coins by 24h volume floor (activity filter off / on):")
    for floor in (1e6, 5e6, 10e6, 25e6, 50e6, 100e6):
        a = sum(1 for r in aged if r["volume"] >= floor)
        b = sum(1 for r in aged if r["volume"] >= floor and r["range_pct"] >= cfg["min_range_pct"])
        print(f"  at least {floor / 1e6:>5.0f}M USDT: {a:4d} / {b:4d}")
    chosen = select_symbols(rows, cfg)
    print(f"\nWith your settings (volume >= {cfg['min_quote_volume'] / 1e6:.0f}M, 24h range >= {cfg['min_range_pct']}%, "
          f"top_n {cfg['top_n']}): {len(chosen)} coins")
    if mexc_listed is not None:
        n_mexc = sum(1 for s in chosen if on_mexc(s, mexc_listed))
        print(f"Of those, {n_mexc} are also listed on MEXC futures and {len(chosen) - n_mexc} are Binance only")
    print("Biggest 15:", ", ".join(chosen[:15]))
    print("Smallest 15:", ", ".join(chosen[-15:]))


def main():
    ap = argparse.ArgumentParser(description="Momentum strategy scanner for Binance futures")
    ap.add_argument("--list-universe", action="store_true", help="show how many coins pass the filters and exit")
    ap.add_argument("--check", metavar="SYMBOL", help="print recent signals for one symbol and exit")
    ap.add_argument("--once", action="store_true", help="scan once now and exit")
    ap.add_argument("--dry-run", action="store_true", help="print signals instead of sending to Telegram")
    ap.add_argument("--symbols", help="comma separated symbols instead of the filtered list")
    ap.add_argument("--top", type=int, help="cap the number of coins (biggest volume first)")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = dict(CFG)
    if cfg["timeframe"] not in ("15m", "30m"):
        sys.exit("TIMEFRAME must be 15m or 30m")
    if args.top:
        cfg["top_n"] = args.top

    token = os.getenv("TELEGRAM_BOT_TOKEN", "")
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "")
    needs_telegram = not (args.dry_run or args.check or args.list_universe)
    if needs_telegram and not (token and chat_id):
        sys.exit("Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID, or use --dry-run")

    api = Api()
    cache = HtfCache()
    state = load_state()
    mexc_listed = load_mexc() if cfg["mexc_tag"] else None

    if args.list_universe:
        list_universe(api, cfg, mexc_listed)
        return
    if args.check:
        _, ticks = fetch_market(api, cfg)
        run_check(api, args.check.upper(), ticks, cfg, mexc_listed)
        return

    if args.symbols:
        _, ticks = fetch_market(api, cfg)
        symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
    else:
        symbols, ticks = load_universe(api, cfg)
    log.info("Watching %d coins on %s", len(symbols), cfg["timeframe"])

    if args.once:
        scan(api, cache, symbols, ticks, cfg, state, args.dry_run, token, chat_id, mexc_listed)
        return

    if not args.dry_run:
        tg_send(token, chat_id, f"Scanner started: {len(symbols)} coins, {cfg['timeframe']}")
    last_refresh = time.time()
    step = INTERVAL_MS[cfg["timeframe"]] // 1000
    while True:
        next_close = (int(time.time()) // step + 1) * step + SCAN_DELAY_S
        time.sleep(max(0, next_close - time.time()))
        if time.time() - last_refresh > 86400:       # refresh the coin list and MEXC list once a day
            try:
                if not args.symbols:
                    symbols, ticks = load_universe(api, cfg)
                if cfg["mexc_tag"]:
                    mexc_listed = load_mexc() or mexc_listed
                last_refresh = time.time()
                log.info("Coin list refreshed: %d coins", len(symbols))
            except Exception as e:
                log.warning("Could not refresh the coin list: %s", e)
        try:
            scan(api, cache, symbols, ticks, cfg, state, args.dry_run, token, chat_id, mexc_listed)
        except Exception as e:
            log.exception("Scan crashed: %s", e)


if __name__ == "__main__":
    main()
