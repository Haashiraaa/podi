"""Request and response models of the HTTP API. Shared models live in backend/src/schemas.py."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field, computed_field, field_validator

from backend.src.schemas import ScanConfig

MIN_PASSWORD = 8
MAX_PASSWORD = 128  # argon2 is slow on purpose; a cap stops huge passwords from tying it up


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=MAX_PASSWORD)

    @field_validator("email")
    @classmethod
    def lower_case(cls, email: str) -> str:
        return email.lower()


class RegisterIn(Credentials):
    password: str = Field(min_length=MIN_PASSWORD, max_length=MAX_PASSWORD)


class LoginIn(Credentials):
    pass


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    is_admin: bool
    email_verified_at: datetime | None
    created_at: datetime

    @computed_field
    @property
    def email_verified(self) -> bool:
        return self.email_verified_at is not None


class UsageOut(BaseModel):
    """How many someone has, and the most they may have (None: no limit)."""

    used: int
    limit: int | None


class LimitsOut(BaseModel):
    setups: UsageOut
    channels: UsageOut


class AdminUserOut(UserOut):
    """A user as an admin sees them. max_* empty means the server default."""

    is_active: bool
    max_setups: int | None
    max_channels: int | None
    limits: LimitsOut


class AdminUserPatch(BaseModel):
    """Only the fields sent change. Send max_setups or max_channels as null to go back to
    the server default."""

    model_config = ConfigDict(extra="forbid")

    is_active: bool | None = None
    is_admin: bool | None = None
    max_setups: int | None = Field(default=None, ge=0, le=1000)
    max_channels: int | None = Field(default=None, ge=0, le=1000)


class ForgotPasswordIn(BaseModel):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def lower_case(cls, email: str) -> str:
        return email.lower()


class LinkTokenIn(BaseModel):
    """The token from an emailed link (the part after #token=)."""

    token: str = Field(min_length=20, max_length=200)


class ResetPasswordIn(LinkTokenIn):
    new_password: str = Field(min_length=MIN_PASSWORD, max_length=MAX_PASSWORD)


class MessageOut(BaseModel):
    message: str


class TokenOut(BaseModel):
    """access_token is empty for the web app, which only uses the cookie."""

    access_token: str
    token_type: str = "bearer"
    user: UserOut


class SetupIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    enabled: bool = True
    config: ScanConfig = Field(default_factory=ScanConfig)
    channel_id: int | None = None  # one of your channels; it replaces config's notifier


class SetupPatch(BaseModel):
    """Only the fields sent change. A new config replaces the old one whole."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=100)
    enabled: bool | None = None
    config: ScanConfig | None = None
    channel_id: int | None = None  # send 0 to stop using a channel


class SetupOut(BaseModel):
    """config is the stored setup without secret settings (see api/plugin_configs.py)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    enabled: bool
    config: dict[str, Any]
    channel_id: int | None
    created_at: datetime
    updated_at: datetime


class SignalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    symbol: str
    timeframe: str
    side: int  # 1 long, -1 short
    kind: str
    candle_open_time: int  # ms since the epoch
    payload: dict[str, Any]  # the whole signal: entry, stop, targets, notes
    created_at: datetime
    sent_at: datetime | None


class PluginOut(BaseModel):
    """One plug-in a setup can pick, with the JSON schema of its settings."""

    name: str
    settings_schema: dict[str, Any]


class ChannelIn(BaseModel):
    """settings may hold secrets (a Telegram bot_token): they are stored encrypted."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    kind: str = Field(min_length=1, max_length=50)  # a notifier plug-in, e.g. telegram
    settings: dict[str, Any] = Field(default_factory=dict)


class ChannelPatch(BaseModel):
    """settings sent are merged into the stored ones; a secret left out keeps its old value."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=100)
    settings: dict[str, Any] | None = None


class ChannelOut(BaseModel):
    id: int
    name: str
    kind: str
    settings: dict[str, Any]  # without secrets
    secrets_set: list[str]  # which secrets are stored, never their values
    created_at: datetime
    updated_at: datetime


class ChannelTestOut(BaseModel):
    sent: bool
