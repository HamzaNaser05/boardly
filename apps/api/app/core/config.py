"""App settings, read from environment variables or the .env file."""

from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# A short key is easy to guess, and whoever knows the key can make valid tokens.
JWT_SECRET_MIN_LENGTH = 32


class Settings(BaseSettings):
    # Look for .env in this folder first, then in the repo root (apps/api -> ../../.env).
    # Real environment variables always win over the file.
    model_config = SettingsConfigDict(env_file=(".env", "../../.env"), extra="ignore")

    database_url: str  # e.g. postgresql+asyncpg://user:password@localhost:5432/boardly
    redis_url: str  # e.g. redis://localhost:6379/0

    # The key that signs access tokens. SecretStr hides it when printed or logged.
    jwt_secret: SecretStr = Field(min_length=JWT_SECRET_MIN_LENGTH)


@lru_cache
def get_settings() -> Settings:
    """Create the settings once and reuse them (lru_cache remembers the result)."""
    return Settings()
