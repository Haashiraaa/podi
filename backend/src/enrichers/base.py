"""What every enricher plug-in looks like."""

from __future__ import annotations

from abc import abstractmethod
from typing import Any, ClassVar

from backend.src.plugins import Plugin
from backend.src.schemas import Signal


class Enricher(Plugin):
    """Adds extra facts to a signal, such as whether the coin is listed on another exchange."""

    kind = "enricher"
    registry: ClassVar = {}

    @abstractmethod
    def enrich(self, signal: Signal) -> dict[str, Any]:
        """Facts to merge into `signal.extras`. Empty when there is nothing to add."""
