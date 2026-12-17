"""Runs every enabled scan setup in the database on each candle close.

Run with: python -m backend.src.workers.scheduler

Every 15 minutes, just after the candles close, it reads the enabled setups, keeps one ready
scanner per setup (rebuilt when the setup changes) and scans the ones whose timeframe just
closed. Sent signals are stored in the `signals` table, so a restart never sends one twice.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from pydantic import ValidationError
from sqlalchemy.orm import Session

from backend.src.db import queries
from backend.src.db.orm.tables import ScanSetup
from backend.src.db.session import create_session
from backend.src.engine import DbSentSignals, Plugins, Scanner
from backend.src.error_log import record_error
from backend.src.exceptions.errors import EncryptionError
from backend.src.notifiers.channels import channel_choice
from backend.src.schemas import SCAN_SECONDS, ScanConfig

TICK_S = min(SCAN_SECONDS.values())  # every scan timeframe closes on a 15 minute mark
SCAN_DELAY_S = 6  # candles are complete on the exchange a few seconds after the close

log = logging.getLogger("scheduler")

ScannerFactory = Callable[[ScanConfig], Scanner]


@dataclass
class SetupRow:
    """What the scheduler needs from a scan_setups row."""

    id: int
    config: ScanConfig


@dataclass
class Runner:
    """A ready scanner for one setup, with its coin list."""

    setup_id: int
    config: ScanConfig
    scanner: Scanner
    symbols: list[str] = field(default_factory=list)
    refreshed_at: float = 0.0


def build_scanner(config: ScanConfig) -> Scanner:
    return Scanner(config, Plugins.from_config(config))


def closes_at(timeframe: str, tick: int) -> bool:
    """True when a candle of this timeframe closes at this tick (seconds since the epoch)."""
    return tick % SCAN_SECONDS[timeframe] == 0


def current_tick(now: float) -> int:
    """The latest 15 minute mark at or before now, ignoring the scan delay."""
    return int(now - SCAN_DELAY_S) // TICK_S * TICK_S


class Scheduler:
    def __init__(
        self,
        sessions: Callable[[], Session] = create_session,
        build: ScannerFactory = build_scanner,
    ) -> None:
        self.sessions = sessions
        self.build = build
        self.runners: dict[int, Runner] = {}

    def load_setups(self) -> list[SetupRow]:
        """Enabled setups with a valid config. A broken one is logged and skipped."""
        with self.sessions() as session:
            return [row for setup in queries.enabled_setups(session) if (row := self.parse(setup))]

    def parse(self, setup: ScanSetup) -> SetupRow | None:
        """The setup's config, with its channel (secrets decrypted) as the notifier."""
        try:
            config = ScanConfig.model_validate(setup.config)
            if setup.channel is not None:
                config = config.model_copy(update={"notifier": channel_choice(setup.channel)})
        except (ValidationError, EncryptionError) as exc:
            log.error("setup %s can't run, skipped: %s", setup.id, exc)
            return None
        return SetupRow(setup.id, config)

    def runner_for(self, row: SetupRow) -> Runner:
        """The cached runner, rebuilt when the setup's config changed."""
        runner = self.runners.get(row.id)
        if runner is None or runner.config != row.config:
            runner = Runner(row.id, row.config, self.build(row.config))
            self.runners[row.id] = runner
        return runner

    def safe_runner(self, row: SetupRow) -> Runner | None:
        """The setup's runner, or None when its plug-ins can't be built (logged and saved),
        so one broken setup never stops the others."""
        try:
            return self.runner_for(row)
        except Exception as exc:
            log.exception("setup %s: can't be built, skipped", row.id)
            record_error(exc, f"scheduler: setup {row.id} build")
            return None

    def tick(self, tick: int) -> int:
        """Scans every setup whose candle closed at this tick. Returns how many ran."""
        rows = self.load_setups()
        self.runners = {r.id: runner for r in rows if (runner := self.safe_runner(r))}
        due = [self.runners[r.id] for r in rows if r.id in self.runners and closes_at(r.config.timeframe, tick)]
        for runner in due:
            self.run(runner, deadline=tick + SCAN_SECONDS[runner.config.timeframe])
        return len(due)

    def run(self, runner: Runner, deadline: float | None = None) -> None:
        """One scan for one setup, stopping at `deadline` (the next candle close). Errors
        are logged; the other setups still run."""
        try:
            self.refresh(runner)
            runner.scanner.scan(runner.symbols, DbSentSignals(self.sessions, runner.setup_id), deadline)
        except Exception as exc:
            log.exception("setup %s: scan failed", runner.setup_id)
            record_error(exc, f"scheduler: setup {runner.setup_id} scan")

    def refresh(self, runner: Runner) -> None:
        """Reloads the coin list when it is older than the setup allows."""
        max_age = runner.scanner.config.universe_refresh_h * 3600
        if runner.symbols and time.time() - runner.refreshed_at < max_age:
            return
        runner.symbols = runner.scanner.universe()
        runner.refreshed_at = time.time()
        log.info("setup %s: watching %d coins", runner.setup_id, len(runner.symbols))

    def run_forever(self) -> None:
        log.info("scheduler started")
        while True:
            sleep_until_next_tick()
            ran = self.tick(current_tick(time.time()))
            log.info("tick done: %d setups scanned", ran)


def sleep_until_next_tick() -> None:
    now = time.time()
    next_tick = (int(now) // TICK_S + 1) * TICK_S + SCAN_DELAY_S
    time.sleep(max(0.0, next_tick - now))


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    Scheduler().run_forever()


if __name__ == "__main__":
    main()
