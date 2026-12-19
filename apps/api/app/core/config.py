"""App settings, read from environment variables or the .env file."""

from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# A short key is easy to guess, and whoever knows the key can make valid tokens.
JWT_SECRET_MIN_LENGTH = 32

# Mailpit, the local mail catcher from docker-compose.yml, listens on this port.
MAILPIT_SMTP_PORT = 1025


class Settings(BaseSettings):
    # Look for .env in this folder first, then in the repo root (apps/api -> ../../.env).
    # Real environment variables always win over the file.
    model_config = SettingsConfigDict(env_file=(".env", "../../.env"), extra="ignore")

    database_url: str  # e.g. postgresql+asyncpg://user:password@localhost:5432/boardly
    redis_url: str  # e.g. redis://localhost:6379/0

    # The key that signs access tokens. SecretStr hides it when printed or logged.
    jwt_secret: SecretStr = Field(min_length=JWT_SECRET_MIN_LENGTH)

    # Email over SMTP (ADR 0014). The defaults are Mailpit, so a fresh clone works with
    # no setup. For Gmail, put its values in .env (see .env.example).
    smtp_host: str = "localhost"
    smtp_port: int = MAILPIT_SMTP_PORT
    smtp_user: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_use_tls: bool = False
    mail_from: str = "boardly@localhost"

    # Where the frontend runs. Links in emails start with this address.
    frontend_url: str = "http://localhost:5173"


@lru_cache
def get_settings() -> Settings:
    """Create the settings once and reuse them (lru_cache remembers the result)."""
    return Settings()
