"""Konfiguracja mock-bank ze zmiennych `MOCK_BANK_*` (ADR 0001 §4)."""

from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEFAULT_DB = Path(__file__).resolve().parent / "data" / "bank.sqlite"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MOCK_BANK_", env_file=".env", extra="ignore")

    token: str = Field(default="dev-mock-bank-token-change-me")
    database_path: str = Field(default=str(_DEFAULT_DB))
    confirmation_ttl_s: float = Field(default=300.0, gt=0)
    # Sentry (SH-09): pusty DSN = monitoring wyłączony.
    environment: str = "local"
    sentry_dsn: SecretStr = SecretStr("")
    sentry_release: str = ""
