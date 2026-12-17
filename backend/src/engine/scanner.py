"""The scan loop's building block: one pass over the coins with the chosen plug-ins."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from functools import partial

from backend.src.engine.candles import CandleCache, load_frames
from backend.src.engine.state import SentStore
from backend.src.enrichers.base import Enricher
from backend.src.filters.base import CoinFilter
from backend.src.notifiers.base import Notifier
from backend.src.schemas import TIMEFRAME_SECONDS, Market, ScanConfig, Signal, StrategyResult
from backend.src.sources.base import DataSource, decimals_from_tick
from backend.src.strategies.base import Strategy

log = logging.getLogger(__name__)
DEFAULT_TICK = "0.0001"


@dataclass
class Evaluation:
    """A strategy's answer for one coin, with the open times of the base candles it saw."""

    result: StrategyResult
    open_times: list[int]

    def latest_signal(self) -> Signal | None:
        """The signal on the last closed candle, if there is one."""
        signals = self.result.signals
        if signals and signals[-1].candle_open_time == self.open_times[-1]:
            return signals[-1]
        return None


@dataclass(frozen=True)
class Failed:
    """A coin whose evaluation raised an error."""

    symbol: str


@dataclass(frozen=True)
class Late:
    """A coin not evaluated because the scan ran past its deadline."""

    symbol: str


@dataclass
class ScanReport:
    coins: int = 0
    sent: list[Signal] = field(default_factory=list)
    failed: int = 0
    skipped: int = 0
    late: int = 0  # not evaluated: the scan ran out of time
    stale: int = 0  # found, but a newer candle had closed by delivery, so not sent


def is_fresh(signal: Signal, now: float) -> bool:
    """True until the candle after the signal's candle closes. Later, the price has moved on
    and the entry may already be gone, so a slow scan must not send it."""
    length_ms = TIMEFRAME_SECONDS[signal.timeframe] * 1000
    return now * 1000 < signal.candle_open_time + 2 * length_ms


@dataclass
class Plugins:
    source: DataSource
    coin_filter: CoinFilter
    strategy: Strategy
    enrichers: list[Enricher]
    notifier: Notifier

    @classmethod
    def from_config(cls, config: ScanConfig) -> Plugins:
        return cls(
            source=DataSource.from_choice(config.source),
            coin_filter=CoinFilter.from_choice(config.coin_filter),
            strategy=Strategy.from_choice(config.strategy),
            enrichers=[Enricher.from_choice(c) for c in config.enrichers],
            notifier=Notifier.from_choice(config.notifier),
        )


class Scanner:
    """Loads the coin list, evaluates each coin and delivers new signals."""

    def __init__(self, config: ScanConfig, plugins: Plugins) -> None:
        self.config = config
        self.plugins = plugins
        self.cache = CandleCache(plugins.source)
        self.ticks: dict[str, str] = {}
        self.clock: Callable[[], float] = time.time  # tests replay old candles with their own clock

    def markets(self) -> list[Market]:
        """Every market of the source. Also remembers tick sizes for price decimals."""
        markets = self.plugins.source.list_markets()
        self.ticks = {m.symbol: m.tick_size for m in markets}
        return markets

    def universe(self) -> list[str]:
        return self.plugins.coin_filter.select(self.markets())

    def evaluate(self, symbol: str) -> Evaluation | None:
        """None when the coin has too little history."""
        tf, strategy = self.config.timeframe, self.plugins.strategy
        frames = load_frames(self.cache, symbol, tf, strategy.requirements(tf))
        if len(frames[tf]) < self.config.min_bars:
            return None
        result = strategy.evaluate(symbol, tf, frames)
        return Evaluation(result, frames[tf]["ot"].astype("int64").tolist())

    def finish(self, signal: Signal) -> Signal:
        """Adds price decimals and every enricher's facts."""
        signal.decimals = decimals_from_tick(self.ticks.get(signal.symbol, DEFAULT_TICK))
        for enricher in self.plugins.enrichers:
            signal.extras.update(enricher.enrich(signal))
        return signal

    def scan(self, symbols: list[str], sent: SentStore, deadline: float | None = None) -> ScanReport:
        """One pass: evaluate every coin, then deliver the signals not sent before. Coins not
        started by `deadline` (seconds since the epoch) are left for the next scan."""
        t0 = time.time()
        report = ScanReport(coins=len(symbols))
        fresh = self.collect(symbols, sent, report, deadline)
        self.deliver(fresh, sent, report)
        log.info("scan done in %.0fs: %d coins, %d new signals, %d failed, %d skipped, %d late, %d stale",
                 time.time() - t0, report.coins, len(fresh), report.failed, report.skipped,
                 report.late, report.stale)
        return report

    def collect(self, symbols: list[str], sent: SentStore, report: ScanReport,
                deadline: float | None = None) -> list[Signal]:
        with ThreadPoolExecutor(max_workers=self.config.workers) as pool:
            outcomes = list(pool.map(partial(self.timed_evaluate, deadline=deadline), symbols))
        report.failed = sum(isinstance(o, Failed) for o in outcomes)
        report.late = sum(isinstance(o, Late) for o in outcomes)
        report.skipped = sum(o is None for o in outcomes)
        signals = [o.latest_signal() for o in outcomes if isinstance(o, Evaluation)]
        return [s for s in signals if s and sent.is_new(s)]

    def timed_evaluate(self, symbol: str, deadline: float | None) -> Evaluation | Failed | Late | None:
        if deadline is not None and self.clock() > deadline:
            return Late(symbol)
        return self.safe_evaluate(symbol)

    def safe_evaluate(self, symbol: str) -> Evaluation | Failed | None:
        """One bad coin must not stop the scan: errors are logged and counted."""
        try:
            return self.evaluate(symbol)
        except Exception as exc:
            log.warning("%s failed: %s", symbol, exc)
            return Failed(symbol)

    def deliver(self, signals: list[Signal], sent: SentStore, report: ScanReport) -> None:
        for signal in signals:
            if not is_fresh(signal, self.clock()):
                log.warning("%s %s: a newer candle has closed, signal not sent", signal.symbol, signal.timeframe)
                report.stale += 1
                continue
            ok = self.plugins.notifier.notify(self.finish(signal))
            sent.record(signal, ok)
            if ok:
                report.sent.append(signal)
        if report.sent:
            sent.save()
