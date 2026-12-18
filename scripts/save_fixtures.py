"""Save real Binance candles and the signals Momentum v4 gives on them, as test data.

Run it once on a machine that can reach Binance, then commit what it writes:

    python -m scripts.save_fixtures                       # the default coins
    python -m scripts.save_fixtures --symbols BTCUSDT,SOLUSDT

It writes, for each coin, into tests/backend/fixtures/candles/:

    <SYMBOL>.json   the 30m, 1h and 4h candles exactly as a scan uses them, plus the
                    signals and end state Momentum v4 computed on them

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
from haashi.utility import FileHandler

from backend.src.engine.candles import CandleCache, load_frames
from backend.src.schemas import ScanConfig
from backend.src.sources.base import DataSource, now_ms
from backend.src.sources.binance_futures import BinanceFutures
from backend.src.strategies.momentum_v4 import MomentumV4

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


def make_source() -> DataSource:
    return BinanceFutures()


def record(cache: CandleCache, symbol: str, config: ScanConfig) -> dict[str, Any] | None:
    """Fetch candles the way a scan does and run the strategy on them."""
    tf, strategy = config.timeframe, MomentumV4()
    frames = load_frames(cache, symbol, tf, strategy.requirements(tf))
    if len(frames[tf]) < config.min_bars:
        return None
    regime_tf, sr_tf = strategy.settings.regime_tf, strategy.settings.sr_tf
    df_base, df_regime, df_sr = frames[tf], frames[regime_tf], frames[sr_tf]
    result = strategy.run(df_base, df_regime, df_sr)
    return {
        "symbol": symbol,
        "recorded_at_ms": now_ms(),
        "timeframes": {"base": tf, "regime": regime_tf, "sr": sr_tf},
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
    config = ScanConfig()
    cache = CandleCache(make_source())
    args.out.mkdir(parents=True, exist_ok=True)

    failed = 0
    for symbol in symbols:
        symbol = symbol.strip().upper()
        try:
            data = record(cache, symbol, config)
        except Exception as exc:  # one coin must not stop the rest
            print(f"{symbol}: failed ({exc})")
            failed += 1
            continue
        if data is None:
            print(f"{symbol}: skipped, not enough history")
            continue
        path = args.out / f"{symbol}.json"
        FileHandler().save_txt(json.dumps(data, separators=(",", ":")) + "\n", path)  # atomic
        print(f"{symbol}: {len(data['expected']['events'])} signals -> {path}")
        time.sleep(0.2)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
