"""Runs scans: picks the plug-ins from a scan setup, fetches candles, delivers new signals."""

import backend.src.enrichers  # noqa: F401  (registers the built-in plug-ins)
import backend.src.filters  # noqa: F401
import backend.src.notifiers  # noqa: F401
import backend.src.sources  # noqa: F401
import backend.src.strategies  # noqa: F401
from backend.src.engine.scanner import Evaluation, Plugins, Scanner, ScanReport
from backend.src.engine.state import DbSentSignals, SentSignals, SentStore

__all__ = [
    "DbSentSignals",
    "Evaluation",
    "Plugins",
    "ScanReport",
    "Scanner",
    "SentSignals",
    "SentStore",
]
