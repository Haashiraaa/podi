"""Coin filter plug-ins: pick which markets a scan looks at."""

from backend.src.filters.volume import VolumeFilter

__all__ = ["VolumeFilter"]
