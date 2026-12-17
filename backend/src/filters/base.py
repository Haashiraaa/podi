"""What every coin filter plug-in looks like."""

from __future__ import annotations

from abc import abstractmethod
from typing import ClassVar

from backend.src.plugins import Plugin
from backend.src.schemas import Market


class CoinFilter(Plugin):
    """Picks which markets a scan looks at."""

    kind = "coin filter"
    registry: ClassVar = {}

    @abstractmethod
    def select(self, markets: list[Market]) -> list[str]:
        """Symbols to scan, most important first."""
