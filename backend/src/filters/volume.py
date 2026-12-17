"""The volume and activity filter the original scanner used."""

from __future__ import annotations

from backend.src.filters.base import CoinFilter
from backend.src.schemas import Market, VolumeFilterSettings


class VolumeFilter(CoinFilter):
    """Enough 24h volume, enough movement, listed long enough; biggest volume first."""

    name = "volume"
    settings_model = VolumeFilterSettings
    settings: VolumeFilterSettings

    def select(self, markets: list[Market]) -> list[str]:
        chosen = sorted((m for m in markets if self.passes(m)), key=lambda m: -m.quote_volume)
        if self.settings.top_n > 0:
            chosen = chosen[: self.settings.top_n]
        return [m.symbol for m in chosen]

    def passes(self, market: Market) -> bool:
        s = self.settings
        return (
            market.quote_volume >= s.min_quote_volume
            and market.range_pct >= s.min_range_pct
            and market.age_days >= s.min_listing_days
        )
