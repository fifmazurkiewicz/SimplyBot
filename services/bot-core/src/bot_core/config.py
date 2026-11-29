"""Konfiguracja bot-core ze zmiennych `BOT_CORE_*` (lista w `.env.example`)."""

from decimal import Decimal
from typing import Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="BOT_CORE_", env_file=".env", extra="ignore")

    # local/test: tryb deweloperski bez kont (D-83). production wymaga CORE-14 (S2).
    environment: Literal["local", "test", "production"] = "local"
    # fake w MVP (D-85); http dopiero z prawdziwym Raggerem (S4).
    knowledge_client: Literal["fake", "http"] = "fake"
    classifier_backend: Literal["openrouter", "stub"] = "openrouter"
    classifier_threshold: float = Field(default=0.75, ge=0, le=1, allow_inf_nan=False)
    openrouter_api_key: SecretStr = Field(
        default=SecretStr(""), validation_alias="OPENROUTER_API_KEY"
    )
    # Online OpenRouter spend guard (CORE-02 REV-03); eval ledger remains separate.
    openrouter_daily_spend_limit_usd: Decimal = Field(default=Decimal("5"), gt=0)
    # Multiplier over list price for provider max_price + reservation (REV-04).
    openrouter_price_margin: Decimal = Field(default=Decimal("1.2"), ge=1, le=3)
    timeout_classify_s: float = Field(default=2.0, gt=0, allow_inf_nan=False)

    # Budżet latencji, ADR 0001 §5 (sekundy).
    timeout_knowledge_s: float = Field(default=3.0, gt=0)
    timeout_first_sentence_s: float = Field(default=4.0, gt=0)
    filler_after_s: float = Field(default=0.7, gt=0)
    timeout_tool_s: float = Field(default=2.0, gt=0)

    # mock-bank (CORE-07). Pusty URL → FakeBankClient (jak knowledge fake).
    mock_bank_url: str = ""
    # Ten sam sekret co MOCK_BANK_TOKEN po stronie mock-banku (REV-09: SecretStr).
    mock_bank_token: SecretStr = SecretStr("")

    # Sentry (SH-09): pusty DSN = monitoring wyłączony. Release opcjonalny (np. SHA commita).
    sentry_dsn: SecretStr = SecretStr("")
    sentry_release: str = ""

    @model_validator(mode="after")
    def _filler_before_deadline(self) -> Self:
        if self.filler_after_s >= self.timeout_first_sentence_s:
            raise ValueError("filler_after_s must be lower than timeout_first_sentence_s")
        return self


def check_startup(settings: Settings) -> None:
    """Odmawia startu w konfiguracji, której S0 nie obsługuje bezpiecznie."""
    if settings.environment == "production":
        raise RuntimeError(
            "bot-core bez kont (CORE-14, S2) działa tylko w trybie local/test (D-83)."
        )
    if settings.knowledge_client != "fake":
        raise RuntimeError(
            "W MVP dostępny jest tylko knowledge_client=fake; HTTP do Raggera w S4 (D-85)."
        )
    if settings.mock_bank_url and not settings.mock_bank_token.get_secret_value():
        raise RuntimeError(
            "BOT_CORE_MOCK_BANK_URL wymaga BOT_CORE_MOCK_BANK_TOKEN "
            "(ten sam sekret co MOCK_BANK_TOKEN)."
        )
