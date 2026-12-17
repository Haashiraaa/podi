"""Save real Binance candles and the signals today's scanner gives on them, as test data.

Run it once on a machine that can reach Binance, then commit what it writes:

    python -m scripts.save_fixtures                       # the default coins
    python -m scripts.save_fixtures --symbols BTCUSDT,SOLUSDT

It writes, for each coin, into tests/backend/fixtures/candles/:

    <SYMBOL>.json   the 30m, 1h and 4h candles exactly as the scanner used them, plus the
                    signals and end state that backend/src/scanner.py computed on them

The test tests/backend/strategies/momentum_v4/test_recorded.py replays every file through the
strategy and fails if a single signal changes. That is what keeps the plug-in refactor honest.
It reads public market data only. It needs no keys and sends nothing.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path
from typing import Any

import pandas as pd

from backend.src import scanner
from backend.src.sources.base import DataSource, drop_forming, now_ms

DEFAULT_SYMBOLS = [
    "BTCUSDT",
    "ETHUSDT",
    "SOLUSDT",
    "XRPUSDT",
    "DOGEUSDT",
    "1000PEPEUSDT",
    "ZECUSDT",
    "JASMYUSDT",
]
OUT_DIR = Path(__file__).resolve().parent.parent / "tests" / "backend" / "fixtures" / "candles"


def frame_to_rows(df: pd.DataFrame) -> list[list[Any]]:
    """Candles as plain lists: [open time, open, high, low, close, close time]."""
    ot = df["ot"].to_numpy(dtype="int64").tolist()
    ct = df["ct"].to_numpy(dtype="int64").tolist()
    prices = df[["open", "high", "low", "close"]].to_numpy(dtype=float).tolist()
    return [[t, *p, c] for t, p, c in zip(ot, prices, ct, strict=True)]


def plain(value: Any) -> Any:  # noqa: ANN401  (turns any numpy value into JSON)
    """numpy numbers and NaN into JSON-safe Python values."""
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [plain(v) for v in value]
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float) and math.isnan(value):
        return None
    return value


def record(source: DataSource, symbol: str, cfg: dict[str, Any]) -> dict[str, Any] | None:
    """Fetch candles the way process_symbol does and run the strategy on them."""
    tf = cfg["timeframe"]
    df_base = drop_forming(source.fetch_candles(symbol, tf, scanner.CACHE_BARS[tf]))
    if len(df_base) < cfg["min_bars"]:
        return None
    df_regime = source.fetch_candles(symbol, cfg["regime_tf"], scanner.CACHE_BARS[cfg["regime_tf"]])
    df_sr = source.fetch_candles(symbol, cfg["sr_tf"], scanner.CACHE_BARS[cfg["sr_tf"]])
    result = scanner.analyze(df_base, df_regime, df_sr, cfg)
    return {
        "symbol": symbol,
        "recorded_at_ms": now_ms(),
        "timeframes": {"base": tf, "regime": cfg["regime_tf"], "sr": cfg["sr_tf"]},
        "candles": {
            "base": frame_to_rows(df_base),
            "regime": frame_to_rows(df_regime),
            "sr": frame_to_rows(df_sr),
        },
        "expected": plain(result),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Save real candles and their signals as test data.")
    ap.add_argument("--symbols", help="comma separated, default: " + ",".join(DEFAULT_SYMBOLS))
    ap.add_argument("--out", type=Path, default=OUT_DIR, help="folder to write to")
    args = ap.parse_args(argv)

    symbols = args.symbols.split(",") if args.symbols else DEFAULT_SYMBOLS
    cfg = dict(scanner.CFG)
    source = scanner.make_source(cfg)
    args.out.mkdir(parents=True, exist_ok=True)

    failed = 0
    for symbol in symbols:
        symbol = symbol.strip().upper()
        try:
            data = record(source, symbol, cfg)
        except Exception as exc:  # one coin must not stop the rest
            print(f"{symbol}: failed ({exc})")
            failed += 1
            continue
        if data is None:
            print(f"{symbol}: skipped, not enough history")
            continue
        path = args.out / f"{symbol}.json"
        path.write_text(json.dumps(data, separators=(",", ":")) + "\n")
        print(f"{symbol}: {len(data['expected']['events'])} signals -> {path}")
        time.sleep(0.2)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
