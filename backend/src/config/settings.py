"""Server settings from environment variables, or from .env in the folder you run from."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from backend.src.exceptions.errors import DatabaseNotConfigured


class Settings(BaseSettings):
    """Read once per process. Names match the variables in .env.example, in lower case."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = ""
    test_database_url: str = ""  # tests only; its name must end in _test
    db_pool_size: int = Field(default=5, ge=1)
    db_max_overflow: int = Field(default=10, ge=0)

    def require_database(self) -> str:
        if not self.database_url:
            raise DatabaseNotConfigured(
                "DATABASE_URL is not set. Add it to .env (see .env.example), e.g.\n"
                "  DATABASE_URL=postgresql+psycopg://podi:PASSWORD@localhost:5432/podi"
            )
        return self.database_url


@lru_cache
def get_settings() -> Settings:
    return Settings()
