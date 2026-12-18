"""Server settings from environment variables, or from .env in the folder you run from."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from backend.src.exceptions.errors import ConfigError, DatabaseNotConfigured
from backend.src.schemas import MailConfig

MIN_SECRET_LENGTH = 32


class Settings(BaseSettings):
    """Read once per process. Names match the variables in .env.example, in lower case."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = ""
    test_database_url: str = ""  # tests only; its name must end in _test
    db_pool_size: int = Field(default=5, ge=1)
    db_max_overflow: int = Field(default=10, ge=0)

    jwt_secret: str = ""  # signs login tokens; openssl rand -hex 32
    jwt_expire_minutes: int = Field(default=7 * 24 * 60, ge=1)  # a login lasts a week
    encryption_key: str = ""  # Fernet keys, newest first: "new,old"; scripts/setup/encryption_key.py
    cookie_secure: bool = False  # True once the site is served over https
    log_level: str = "INFO"  # DEBUG, INFO, WARNING, ERROR
    log_json: bool = False  # one JSON object per line, for log collectors on a server
    error_log_dir: str = "logs"  # errors with tracebacks, as JSON lines (backend/src/logger.py)
    cors_origins: list[str] = ["http://localhost:5173"]  # where the web app is served from
    # How many setups and channels a person may have, unless an admin sets their own number
    default_max_setups: int = Field(default=3, ge=0)
    default_max_channels: int = Field(default=3, ge=0)

    # Email to users (confirm your address, reset your password). If any of host, user,
    # password, from or base URL is empty, email is off. Port 465 uses SSL from the start;
    # any other port (587) uses STARTTLS.
    mail_smtp_host: str = ""
    mail_smtp_port: int = 465
    mail_smtp_user: str = ""
    mail_smtp_password: str = ""
    mail_from: str = ""  # e.g. podi <you@gmail.com>
    app_base_url: str = ""  # the web app's address; emailed links start with it

    def mail_config(self) -> MailConfig | None:
        """The mail settings, or None when any of them is missing."""
        base_url = self.app_base_url.strip().rstrip("/")
        values = (self.mail_smtp_host, self.mail_smtp_user, self.mail_smtp_password, self.mail_from, base_url)
        if not all(values):
            return None
        return MailConfig(self.mail_smtp_host, self.mail_smtp_port, self.mail_smtp_user,
                          self.mail_smtp_password, self.mail_from, base_url)

    def require_database(self) -> str:
        if not self.database_url:
            raise DatabaseNotConfigured(
                "DATABASE_URL is not set. Add it to .env (see .env.example), e.g.\n"
                "  DATABASE_URL=postgresql+psycopg://podi:PASSWORD@localhost:5432/podi"
            )
        return self.database_url

    def require_encryption_key(self) -> str:
        if not self.encryption_key.strip():
            raise ConfigError(
                "ENCRYPTION_KEY is not set. Write one into .env with\n"
                "  python -m scripts.setup.encryption_key"
            )
        return self.encryption_key

    def require_jwt_secret(self) -> str:
        if len(self.jwt_secret) < MIN_SECRET_LENGTH:
            raise ConfigError(
                f"JWT_SECRET must be at least {MIN_SECRET_LENGTH} characters. Write one into .env with\n"
                "  python -m scripts.setup.jwt_secret"
            )
        return self.jwt_secret


@lru_cache
def get_settings() -> Settings:
    return Settings()
