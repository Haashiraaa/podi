"""Shared models for the backend: enums, settings (pydantic) and internal state (dataclasses).

Models made for the HTTP API live in backend/src/api/schemas.py instead.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from enum import IntEnum, StrEnum
from typing import Any, Literal, TypedDict

from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field, SecretStr


# --------------------------------------------------------------------------------------
# Enums
# --------------------------------------------------------------------------------------
class Regime(IntEnum):
    """Market regime. The numbers match the Pine script."""

    DOWN = -1
    RANGE = 0
    UP = 1
    TRANSITION = 2


class Side(IntEnum):
    LONG = 1
    SHORT = -1


class SignalKind(StrEnum):
    TREND = "trend"
    RANGE = "range"


class EntryMode(StrEnum):
    PULLBACK = "Pullback"
    CLOSE_BEYOND_EMA = "Close beyond EMA"
    BOTH = "Both"


class MarketType(StrEnum):
    FUTURES = "futures"
    SPOT = "spot"


class RegimeSource(StrEnum):
    HTF = "htf"        # the higher timeframe (4H) regime
    CHART = "chart"    # the base timeframe's own regime
    BOTH = "both"      # both must agree, else TRANSITION


Timeframe = Literal["15m", "30m", "1h", "4h"]
ScanTimeframe = Literal["15m", "30m"]  # timeframes a scan can run on
SCAN_SECONDS: dict[str, int] = {"15m": 900, "30m": 1800}  # candle length of each
TIMEFRAME_SECONDS: dict[str, int] = {**SCAN_SECONDS, "1h": 3600, "4h": 14400}

# --------------------------------------------------------------------------------------
# Type aliases
# --------------------------------------------------------------------------------------
Array = NDArray[Any]
"""A numpy array of per-bar values."""

SettingsDict = dict[str, Any]
"""Settings as a plain dict keyed by the Pine input names (MomentumV4Settings().model_dump())."""

Levels = tuple[Array, Array, Array, Array]
"""Swing highs, their confirm times, swing lows, their confirm times."""


class Indicators(TypedDict):
    """Per-bar indicator series for one timeframe."""

    o: Array
    h: Array
    l: Array  # noqa: E741  (low; the short key matches the other price keys)
    c: Array
    atr: Array
    sma: Array
    ema: Array
    adx: Array
    chop: Array
    raw: Array


class SignalEvent(TypedDict):
    """One signal, as the strategy returns it."""

    i: int
    ot: int
    dir: int
    entry: float
    sl: float
    tp1: float
    tp2: float
    half: bool
    kind: str
    eff: int
    h_reg: int
    h1_reg: int
    width: float
    dist_r: float
    dist_s: float


class MomentumResult(TypedDict):
    """Every signal in the window, plus the state on the last bar."""

    events: list[SignalEvent]
    n: int
    eff_reg: int
    chart_reg: int
    htf_reg: int
    h1_reg: int
    adx: float
    chop: float
    squeeze_lock: bool
    dist_r: float
    dist_s: float
    trade_dir: int
    trade_dist: float
    in_zone: bool


# --------------------------------------------------------------------------------------
# What flows between plug-ins
# --------------------------------------------------------------------------------------
class NoSettings(BaseModel):
    """Settings model for a plug-in that has none."""

    model_config = ConfigDict(extra="forbid")


@dataclass(frozen=True)
class TimeframeNeed:
    """Candles a strategy needs: which timeframe and how many closed bars."""

    timeframe: Timeframe
    bars: int


@dataclass(frozen=True)
class Market:
    """One tradable market as a data source lists it, with what coin filters look at."""

    symbol: str
    quote_volume: float  # 24h volume in the quote currency
    range_pct: float  # 24h high-low as a percent of the last price
    age_days: float  # days since listing
    tick_size: str = "0.0001"


class Signal(BaseModel):
    """A trade signal in the shared format every strategy returns and every notifier accepts."""

    symbol: str
    timeframe: Timeframe
    side: Side
    kind: SignalKind
    half_size: bool = False
    entry: float
    sl: float
    tp1: float
    tp2: float
    candle_open_time: int  # ms since the epoch, of the candle that gave the signal
    decimals: int | None = None  # price decimals of the market, from its tick size
    headline: str = ""  # one line from the strategy shown under the title, e.g. the market condition
    notes: list[str] = Field(default_factory=list)  # more lines from the strategy, shown after the prices
    context: dict[str, Any] = Field(default_factory=dict)  # strategy-specific facts
    extras: dict[str, Any] = Field(default_factory=dict)  # added by enrichers


@dataclass
class StrategyResult:
    """Every signal a strategy found in the window, plus its state on the last bar."""

    signals: list[Signal]
    state: dict[str, Any]


# --------------------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------------------
class BinanceFuturesSettings(BaseModel):
    """Binance USDT-M perpetual futures."""

    model_config = ConfigDict(extra="forbid")

    quote_asset: str = "USDT"
    exclude: list[str] = Field(default_factory=list, description="symbols never listed, e.g. BTCDOMUSDT")
    min_request_interval: float = Field(default=0.12, ge=0, description="seconds between requests")


class VolumeFilterSettings(BaseModel):
    """Which markets are active enough to scan."""

    model_config = ConfigDict(extra="forbid")

    min_quote_volume: float = Field(default=10_000_000, ge=0, description="24h volume in the quote currency")
    min_range_pct: float = Field(default=1.0, ge=0, description="24h high-low as a percent of price")
    min_listing_days: float = Field(default=20, ge=0, description="newer listings lack history")
    top_n: int = Field(default=400, ge=0, description="keep the biggest N by volume; 0 keeps all")


class MexcSettings(BaseModel):
    """Where the MEXC futures list comes from and how often it is reloaded."""

    model_config = ConfigDict(extra="forbid")

    url: str = "https://contract.mexc.com/api/v1/contract/detail"
    refresh_hours: float = Field(default=24, gt=0)


class NotifierSettings(BaseModel):
    """What every notifier can switch."""

    model_config = ConfigDict(extra="forbid")

    show_notes: bool = Field(default=True, description="include the strategy's extra lines")


class TelegramSettings(NotifierSettings):
    """A Telegram bot and the chat it posts to."""

    bot_token: SecretStr = SecretStr("")
    chat_id: str = ""
    send_interval: float = Field(default=1.1, ge=0, description="pause after each message (chat limits)")


class PluginChoice(BaseModel):
    """A plug-in picked by name, with its settings (validated by the plug-in itself)."""

    model_config = ConfigDict(extra="forbid")

    name: str
    settings: dict[str, Any] = Field(default_factory=dict)


class ScanConfig(BaseModel):
    """One scan setup: which plug-ins to use and how often to run."""

    model_config = ConfigDict(extra="forbid")

    timeframe: ScanTimeframe = "30m"
    min_bars: int = Field(default=250, ge=1, description="skip coins with fewer closed candles")
    workers: int = Field(default=6, ge=1, description="coins evaluated at the same time")
    scan_delay_s: float = Field(default=6, ge=0, description="wait after the candle closes")
    universe_refresh_h: float = Field(default=24, gt=0, description="how often the coin list reloads")
    state_file: str = "sent_signals.json"
    source: PluginChoice = PluginChoice(name="binance_futures")
    coin_filter: PluginChoice = PluginChoice(name="volume")
    strategy: PluginChoice = PluginChoice(name="momentum_v4")
    enrichers: list[PluginChoice] = Field(default_factory=lambda: [PluginChoice(name="mexc")])
    notifier: PluginChoice = PluginChoice(name="telegram")


class MomentumV4Settings(BaseModel):
    """Momentum v4 settings with their defaults. The names follow the Pine inputs."""

    model_config = ConfigDict(extra="forbid")

    # trend and entry
    sma_len: int = Field(default=50, ge=2)
    ema_len: int = Field(default=9, ge=2)
    slope_bars: int = Field(default=5, ge=1)
    use_slope: bool = True
    min_gap_atr: float = Field(default=0.5, ge=0, description="min gap from price to the SMA, in ATR")
    entry_mode: EntryMode = EntryMode.PULLBACK
    max_stretch: float = Field(default=3.0, gt=0, description="max distance from the EMA, in ATR")
    cooldown_bars: int = Field(default=3, ge=0)
    allow_overlap: bool = True
    zone_atr: float = Field(default=0.5, ge=0, description="a signal stays takeable within this many ATR")
    atr_len: int = Field(default=14, ge=1)
    sl_mult: float = Field(default=1.5, gt=0, description="stop loss distance, in ATR")
    tp1_r: float = Field(default=1.0, gt=0)
    tp2_r: float = Field(default=2.0, gt=0)
    # regime
    use_regime: bool = True
    regime_source: RegimeSource = RegimeSource.HTF
    regime_tf: Timeframe = "4h"
    require_1h: bool = Field(default=True, description="trend signals also need the 1H regime to agree")
    reg_adx_len: int = Field(default=14, ge=1)
    reg_adx_smooth: int = Field(default=1, ge=1)
    adx_trend: float = 25.0
    adx_range: float = 20.0
    chop_len: int = Field(default=14, ge=2)
    chop_high: float = 61.0
    reg_slope: int = Field(default=8, ge=1)
    flat_slope_atr: float = 0.3
    tangle_bars: int = Field(default=20, ge=1)
    tangle_cross: int = Field(default=4, ge=1)
    confirm_bars: int = Field(default=2, ge=1)
    trans_half_size: bool = Field(default=False, description="also signal in TRANSITION, at half size")
    # squeeze
    use_squeeze: bool = True
    bb_len: int = Field(default=20, ge=2)
    bb_mult: float = Field(default=2.0, gt=0)
    sq_lookback: int = Field(default=100, ge=1)
    sq_ratio: float = Field(default=0.7, gt=0)
    # support / resistance (swing points on the 1H chart)
    sr_tf: Timeframe = "1h"
    sr_left: int = Field(default=5, ge=1)
    sr_right: int = Field(default=5, ge=1)
    sr_skip: bool = Field(default=False, description="skip trend signals when the next level is too close")
    sr_min_dist: float = Field(default=1.0, ge=0)
    # range signals (buy near support, sell near resistance, only in a RANGE regime)
    range_mode: bool = True
    range_near: float = Field(default=0.5, ge=0, description="entry within this many ATR of the level")
    range_min_width: float = Field(default=3.0, gt=0, description="support to resistance distance, in ATR")
    range_sl_buffer: float = Field(default=0.5, ge=0, description="stop this many ATR beyond the level")


# --------------------------------------------------------------------------------------
# Strategy state (internal, per scan)
# --------------------------------------------------------------------------------------
@dataclass
class MomentumSeries:
    """Per-bar values for the base timeframe, computed once before the bar loop."""

    o: Array
    h: Array
    lo: Array
    c: Array
    atr: Array
    adx: Array
    chop: Array
    ot: Array
    ct: Array
    chart_reg: Array
    h_reg: Array
    h1_reg: Array
    eff: Array
    sq_lock: Array
    bull: Array
    bear: Array
    buy_trig: Array
    sell_trig: Array
    not_stretched: Array


@dataclass
class TradeState:
    """The last signal's levels and the cooldown counters, carried from bar to bar."""

    direction: int = 0
    entry: float = math.nan
    sl: float = math.nan
    tp1: float = math.nan
    tp2: float = math.nan
    last_end: int = -1000
    last_sig: int = -1000


@dataclass
class BarContext:
    """What one bar needs to decide on a signal."""

    i: int
    e: int  # effective regime
    r1: float | None
    s1: float | None
    dist_r: float
    dist_s: float
    width: float
    half: bool


# --------------------------------------------------------------------------------------
# Logins
# --------------------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class AccessClaims:
    """What a valid login token says: who, and when it was issued (seconds since the epoch)."""

    user_id: int
    issued_at: int


class Resource(StrEnum):
    """What a person's limits count (api/quotas.py)."""

    SETUPS = "setups"
    CHANNELS = "channels"


class TokenPurpose(StrEnum):
    """What an emailed link is for (security/mail_tokens.py)."""

    PASSWORD_RESET = "PASSWORD_RESET"
    EMAIL_VERIFY = "EMAIL_VERIFY"


@dataclass(frozen=True, slots=True)
class MailConfig:
    """How to send email to users (MAIL_* settings). base_url starts every emailed link."""

    host: str
    port: int
    user: str
    password: str
    sender: str
    base_url: str


@dataclass(frozen=True, slots=True)
class Rule:
    """A rate limit: at most `limit` events in `bucket` within `window` seconds."""

    bucket: str
    limit: int
    window: int
