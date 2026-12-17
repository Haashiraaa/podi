"""Command line for the scanner: Binance USDT-M futures -> Momentum v4 -> Telegram by default.

Usage:
  python backend/src/scanner.py --list-universe              # how many coins pass each volume filter
  python backend/src/scanner.py --check SOLUSDT              # recent signals for one coin
  python backend/src/scanner.py --once --dry-run --top 50    # one scan, print instead of sending
  python backend/src/scanner.py                              # run forever (needs the Telegram settings)

Settings come from environment variables (see .env.example). The work itself is done by the
plug-ins in backend/src/ and the engine in backend/src/engine/.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from collections.abc import Mapping

import pandas as pd
from pydantic import ValidationError

from backend.src.engine import Plugins, Scanner, SentSignals
from backend.src.enrichers.mexc import MexcListing
from backend.src.schemas import (
    Market,
    PluginChoice,
    ScanConfig,
    Side,
    Signal,
    VolumeFilterSettings,
)

INTERVAL_S = {"15m": 900, "30m": 1800}
VOLUME_FLOORS = (1e6, 5e6, 10e6, 25e6, 50e6, 100e6)
ENV_FILTER = {"MIN_VOLUME": "min_quote_volume", "MIN_RANGE_PCT": "min_range_pct", "TOP_N": "top_n"}

log = logging.getLogger("scanner")


# --------------------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------------------
def parse_args(argv: list[str] | None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Momentum strategy scanner for Binance futures")
    ap.add_argument("--list-universe", action="store_true", help="show how many coins pass the filters and exit")
    ap.add_argument("--check", metavar="SYMBOL", help="print recent signals for one symbol and exit")
    ap.add_argument("--once", action="store_true", help="scan once now and exit")
    ap.add_argument("--dry-run", action="store_true", help="print signals instead of sending to Telegram")
    ap.add_argument("--symbols", help="comma separated symbols instead of the filtered list")
    ap.add_argument("--top", type=int, help="cap the number of coins (biggest volume first)")
    return ap.parse_args(argv)


def config_from_env(env: Mapping[str, str], args: argparse.Namespace) -> ScanConfig:
    """The scan setup from environment variables and command line flags."""
    filter_settings: dict[str, object] = {key: env[var] for var, key in ENV_FILTER.items() if var in env}
    if args.top:
        filter_settings["top_n"] = args.top
    telegram = {"bot_token": env.get("TELEGRAM_BOT_TOKEN", ""), "chat_id": env.get("TELEGRAM_CHAT_ID", "")}
    notifier = PluginChoice(name="console") if quiet(args) else PluginChoice(name="telegram", settings=telegram)
    return ScanConfig(
        timeframe=env.get("TIMEFRAME", "30m"),  # pyright: ignore[reportArgumentType]  (validated)
        state_file=env.get("STATE_FILE", "sent_signals.json"),
        coin_filter=PluginChoice(name="volume", settings=filter_settings),
        notifier=notifier,
    )


def quiet(args: argparse.Namespace) -> bool:
    """True when nothing is sent to Telegram."""
    return bool(args.dry_run or args.check or args.list_universe)


def needs_telegram(config: ScanConfig) -> bool:
    settings = config.notifier.settings
    return config.notifier.name == "telegram" and not (settings["bot_token"] and settings["chat_id"])


# --------------------------------------------------------------------------------------
# --list-universe
# --------------------------------------------------------------------------------------
def list_universe(scanner: Scanner) -> None:
    rules = VolumeFilterSettings.model_validate(scanner.config.coin_filter.settings)
    markets = scanner.markets()
    aged = [m for m in markets if m.age_days >= rules.min_listing_days]
    print(f"USDT perpetuals trading on Binance futures: {len(markets)} "
          f"({len(aged)} listed at least {rules.min_listing_days:g} days)")
    print_floors(aged, rules)
    chosen = scanner.plugins.coin_filter.select(markets)
    print(f"\nWith your settings (volume >= {rules.min_quote_volume / 1e6:.0f}M, "
          f"24h range >= {rules.min_range_pct}%, top_n {rules.top_n}): {len(chosen)} coins")
    print_mexc_share(scanner, chosen)
    print("Biggest 15:", ", ".join(chosen[:15]))
    print("Smallest 15:", ", ".join(chosen[-15:]))


def print_floors(aged: list[Market], rules: VolumeFilterSettings) -> None:
    print("Coins by 24h volume floor (activity filter off / on):")
    for floor in VOLUME_FLOORS:
        big = [m for m in aged if m.quote_volume >= floor]
        active = sum(m.range_pct >= rules.min_range_pct for m in big)
        print(f"  at least {floor / 1e6:>5.0f}M USDT: {len(big):4d} / {active:4d}")


def mexc_tag(scanner: Scanner) -> MexcListing | None:
    return next((e for e in scanner.plugins.enrichers if isinstance(e, MexcListing)), None)


def print_mexc_share(scanner: Scanner, chosen: list[str]) -> None:
    mexc = mexc_tag(scanner)
    listed = [mexc.listed(s) for s in chosen] if mexc else [None]
    if any(x is None for x in listed):
        return
    n_mexc = sum(bool(x) for x in listed)
    print(f"Of those, {n_mexc} are also listed on MEXC futures and {len(chosen) - n_mexc} are Binance only")


# --------------------------------------------------------------------------------------
# --check
# --------------------------------------------------------------------------------------
def check_line(signal: Signal) -> str:
    when = pd.to_datetime(signal.candle_open_time, unit="ms").strftime("%Y-%m-%d %H:%M")
    side = "LONG " if signal.side == Side.LONG else "SHORT"
    d = signal.decimals or 0
    prices = f"entry {signal.entry:.{d}f}  SL {signal.sl:.{d}f}  TP1 {signal.tp1:.{d}f}  TP2 {signal.tp2:.{d}f}"
    return f"  {when}  {side}  {prices}  [{signal.headline.removeprefix('Condition: ')}]"


def run_check(scanner: Scanner, symbol: str, bars: int = 150) -> None:
    scanner.markets()
    evaluation = scanner.evaluate(symbol)
    if evaluation is None:
        print("Not enough history for", symbol)
        return
    since = evaluation.open_times[-bars:][0]
    print(f"{symbol} {scanner.config.timeframe}: signals in the last {bars} candles (times are UTC)")
    for signal in evaluation.result.signals:
        if signal.candle_open_time >= since:
            print(check_line(scanner.finish(signal)))
    for line in scanner.plugins.strategy.describe(evaluation.result.state):
        print(line)
    mexc = mexc_tag(scanner)
    listed = mexc.listed(symbol) if mexc else None
    if listed is not None:
        print("MEXC:", "listed" if listed else "not listed")


# --------------------------------------------------------------------------------------
# Scanning
# --------------------------------------------------------------------------------------
def pick_symbols(scanner: Scanner, listed: str | None) -> list[str]:
    if not listed:
        return scanner.universe()
    scanner.markets()  # tick sizes for the price decimals
    return [s.strip().upper() for s in listed.split(",") if s.strip()]


def sleep_until_next_close(config: ScanConfig) -> None:
    step = INTERVAL_S[config.timeframe]
    next_close = (int(time.time()) // step + 1) * step + config.scan_delay_s
    time.sleep(max(0.0, next_close - time.time()))


def refresh_symbols(scanner: Scanner, symbols: list[str]) -> list[str]:
    """The coin list again; the old one if Binance does not answer."""
    try:
        fresh = scanner.universe()
    except Exception as exc:
        log.warning("Could not refresh the coin list: %s", exc)
        return symbols
    log.info("Coin list refreshed: %d coins", len(fresh))
    return fresh


def run_forever(scanner: Scanner, symbols: list[str], sent: SentSignals, fixed: bool) -> None:
    config = scanner.config
    scanner.plugins.notifier.send(f"Scanner started: {len(symbols)} coins, {config.timeframe}")
    last_refresh = time.time()
    while True:
        sleep_until_next_close(config)
        if not fixed and time.time() - last_refresh > config.universe_refresh_h * 3600:
            symbols, last_refresh = refresh_symbols(scanner, symbols), time.time()
        try:
            scanner.scan(symbols, sent)
        except Exception as exc:
            log.exception("Scan crashed: %s", exc)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        config = config_from_env(os.environ, args)
    except ValidationError as exc:
        sys.exit(f"Bad setting: {exc}")
    if needs_telegram(config):
        sys.exit("Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID, or use --dry-run")
    scanner = Scanner(config, Plugins.from_config(config))
    if args.list_universe:
        return list_universe(scanner)
    if args.check:
        return run_check(scanner, args.check.upper())
    symbols = pick_symbols(scanner, args.symbols)
    log.info("Watching %d coins on %s", len(symbols), config.timeframe)
    sent = SentSignals(config.state_file, persist=not args.dry_run)
    if args.once:
        scanner.scan(symbols, sent)
        return None
    run_forever(scanner, symbols, sent, fixed=bool(args.symbols))


if __name__ == "__main__":
    main()
