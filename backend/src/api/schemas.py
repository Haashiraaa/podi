"""Request and response models of the HTTP API. Shared models live in backend/src/schemas.py."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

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
    created_at: datetime


class TokenOut(BaseModel):
    """access_token is empty for the web app, which only uses the cookie."""

    access_token: str
    token_type: str = "bearer"
    user: UserOut
