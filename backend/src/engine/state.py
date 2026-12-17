"""Remembers which signals were sent, so a restart does not send them twice."""

from __future__ import annotations

import json
import os
from pathlib import Path


class SentSignals:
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

    def is_new(self, symbol: str, open_time: int) -> bool:
        return self.last.get(symbol) != open_time

    def mark(self, symbol: str, open_time: int) -> None:
        self.last[symbol] = open_time

    def save(self) -> None:
        """Writes to a temporary file first, so a crash never leaves half a file."""
        if not self.persist:
            return
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(self.last))
        os.replace(tmp, self.path)
