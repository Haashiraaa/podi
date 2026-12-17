"""Remembers which signals were sent, so a restart does not send them twice.

Two stores share one shape: a JSON file for the command line scanner, and the `signals`
table for the scheduler, where every signal is kept with its sent time.
"""

from __future__ import annotations

import json
import os
from abc import ABC, abstractmethod
from collections.abc import Callable
from pathlib import Path

from sqlalchemy.orm import Session

from backend.src.schemas import Signal


class SentStore(ABC):
    """What the scanner asks before and after delivering a signal."""

    @abstractmethod
    def is_new(self, signal: Signal) -> bool:
        """True when this coin's signal on this candle was not delivered yet."""

    @abstractmethod
    def record(self, signal: Signal, sent: bool) -> None:
        """Remembers a signal after a delivery attempt. Unsent ones are tried again next scan."""

    def save(self) -> None:  # noqa: B027  (optional hook, empty on purpose)
        """Called once after a scan's deliveries. Nothing to do by default."""


class SentSignals(SentStore):
    """The candle open time of the last signal sent per symbol, kept in a JSON file."""

    def __init__(self, path: str | Path, persist: bool = True) -> None:
        self.path = Path(path)
        self.persist = persist  # False: remember in memory only (dry runs)
        self.last: dict[str, int] = self.load()

    def load(self) -> dict[str, int]:
        try:
            return json.loads(self.path.read_text())
        except (FileNotFoundError, json.JSONDecodeError):
            return {}

    def is_new(self, signal: Signal) -> bool:
        return self.last.get(signal.symbol) != signal.candle_open_time

    def record(self, signal: Signal, sent: bool) -> None:
        if sent:
            self.last[signal.symbol] = signal.candle_open_time

    def save(self) -> None:
        """Writes to a temporary file first, so a crash never leaves half a file."""
        if not self.persist:
            return
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(self.last))
        os.replace(tmp, self.path)


class DbSentSignals(SentStore):
    """The `signals` table of one scan setup. Every signal is stored, sent or not."""

    def __init__(self, sessions: Callable[[], Session], setup_id: int) -> None:
        self.sessions = sessions
        self.setup_id = setup_id

    def is_new(self, signal: Signal) -> bool:
        from backend.src.db import queries  # the command line works without the database

        with self.sessions() as session:
            return not queries.was_sent(session, self.setup_id, signal)

    def record(self, signal: Signal, sent: bool) -> None:
        from backend.src.db import queries

        with self.sessions() as session:
            queries.save_signal(session, self.setup_id, signal, sent)
            session.commit()
