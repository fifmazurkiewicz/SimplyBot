"""Konfiguracja bot-core ze zmiennych `BOT_CORE_*` (lista w `.env.example`)."""

import logging
from decimal import Decimal
from typing import Literal, Self

from pydantic import AliasChoices, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)

DEFAULT_QUERY_REWRITE_MODEL = "google/gemini-3.5-flash-lite"
# D-150: odpowiedź wiedzowa w kanale głosowym (czat zostaje na openrouter.MODEL).
DEFAULT_VOICE_ANSWER_MODEL = "google/gemini-3.5-flash-lite"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="BOT_CORE_",
        env_file=".env",
        extra="ignore",
        populate_by_name=True,
    )

    # local/test: deweloperskie; production wymaga kont (CORE-14, D-83).
    environment: Literal["local", "test", "production"] = "local"
    # http = Ragger (domyślnie); fake tylko w izolowanych testach.
    knowledge_client: Literal["fake", "http"] = "http"
    # Ragger: bez prefiksu BOT_CORE_. Klucz: Bearer + X-API-Key.
    ragger_base_url: str = Field(
        default="",
        validation_alias=AliasChoices("RAGGER_BASE_URL", "RAGGER_URL"),
    )
    ragger_api_key: SecretStr = Field(default=SecretStr(""), validation_alias="RAGGER_API_KEY")
    # Upload PDF (F1): osobny klucz ze scope write; pusty → RAGGER_API_KEY.
    ragger_upload_api_key: SecretStr = Field(
        default=SecretStr(""), validation_alias="RAGGER_UPLOAD_API_KEY"
    )
    # Upload DOCX do grupy: wyłączony, dopóki Ragger nie obsłuży DOCX (feat/rg-docx-ingest).
    group_docs_docx_enabled: bool = False
    classifier_backend: Literal["openrouter", "stub"] = "openrouter"
    classifier_decisions_timeout_s: float = Field(default=4.0, gt=0, le=10, allow_inf_nan=False)
    classifier_history_turns: int = Field(default=5, ge=0, le=5)
    classifier_threshold: float = Field(default=0.75, ge=0, le=1, allow_inf_nan=False)
    openrouter_api_key: SecretStr = Field(
        default=SecretStr(""), validation_alias="OPENROUTER_API_KEY"
    )
    # Online OpenRouter spend guard (CORE-02 REV-03); eval ledger remains separate.
    openrouter_daily_spend_limit_usd: Decimal = Field(default=Decimal("5"), gt=0)
    # Multiplier over list price for provider max_price + reservation (REV-04).
    openrouter_price_margin: Decimal = Field(default=Decimal("1.2"), ge=1, le=3)
    # Langfuse (EVAL-04): bez obu kluczy trace'y są wyłączone. http tylko dla localhostu.
    langfuse_public_key: SecretStr = Field(
        default=SecretStr(""), validation_alias="LANGFUSE_PUBLIC_KEY"
    )
    langfuse_secret_key: SecretStr = Field(
        default=SecretStr(""), validation_alias="LANGFUSE_SECRET_KEY"
    )
    langfuse_host: str = Field(
        default="https://cloud.langfuse.com", validation_alias="LANGFUSE_HOST"
    )
    # D-110: przepisanie pytania klienta na samodzielne zapytanie do Raggera. Domyślnie tani
    # model lite z minimalnym rozumowaniem; env może go nadpisać (pusty = domyślny).
    # Timeout/awaria → zredagowane pytanie klienta + nazwa produktu.
    query_rewrite_enabled: bool = True
    query_rewrite_model: str = DEFAULT_QUERY_REWRITE_MODEL
    query_rewrite_timeout_s: float = Field(default=3.0, gt=0, le=10, allow_inf_nan=False)

    @field_validator("query_rewrite_model")
    @classmethod
    def _blank_rewrite_model_is_default(cls, value: str) -> str:
        # `.env` z pustą wartością (`BOT_CORE_QUERY_REWRITE_MODEL=`) ma dać domyślny model lite.
        return value.strip() or DEFAULT_QUERY_REWRITE_MODEL

    # D-150: model odpowiedzi w głosie; pusty = domyślny lite (minimalne rozumowanie jak w rewrite).
    voice_answer_model: str = DEFAULT_VOICE_ANSWER_MODEL

    @field_validator("voice_answer_model")
    @classmethod
    def _blank_voice_model_is_default(cls, value: str) -> str:
        return value.strip() or DEFAULT_VOICE_ANSWER_MODEL

    # Ragger tylko znajduje dokumenty; model odpowiadający sam ocenia, czy dokument dotyczy produktu
    # z pytania. Do modelu idzie do `answer_max_docs` dokumentów, w limicie znaków kontekstu.
    answer_max_docs: int = Field(default=10, ge=1, le=30)
    answer_max_context_chars: int = Field(default=30000, ge=2000, le=200000)
    # Gemini Live (D-109): klucz tylko po stronie serwera; przeglądarka dostaje jednorazowy token.
    gemini_api_key: SecretStr = Field(default=SecretStr(""), validation_alias="GEMINI_API_KEY")
    # D-127: domyślny język mowy Live; pusty = nie wysyłaj languageCode (wyłącznik awaryjny).
    gemini_live_language: str = Field(default="pl-PL", validation_alias="GEMINI_LIVE_LANGUAGE")
    gemini_live_model: str = Field(default="gemini-4-live", validation_alias="GEMINI_LIVE_MODEL")
    # Limit długości rozmowy głosowej (wspólny z gateway: VOICE_GATEWAY_MAX_CALL_S).
    voice_max_call_s: int = Field(
        default=180, ge=10, le=600, validation_alias="VOICE_GATEWAY_MAX_CALL_S"
    )
    # Tool-calling + reasoning na OpenRouter zwykle >2 s (P0 MVP).
    timeout_classify_s: float = Field(default=8.0, gt=0, allow_inf_nan=False)

    # Budżet latencji, ADR 0001 §5 (sekundy). Tekst: first_sentence >= classify.
    # D-103: budżet wiedzy jest MIĘKKI (tylko flaga/log/trace); twardy timeout to ochrona przed
    # zawieszeniem. Live Ragger: 1,9–3,8 s (Drex budżet 5 s + rerank); 15 s ≈ 4× najgorszy pomiar.
    budget_knowledge_s: float = Field(default=2.0, gt=0)
    timeout_knowledge_s: float = Field(default=15.0, gt=0)
    # Cała tura: classify (≤8 s) + wiedza (≤15 s) + generowanie odpowiedzi.
    timeout_first_sentence_s: float = Field(default=30.0, gt=0)
    # D-115: czat może czekać dłużej niż rozmowa głosowa (głos zostaje na limitach powyżej).
    chat_timeout_knowledge_s: float = Field(default=30.0, gt=0)
    chat_timeout_turn_s: float = Field(default=45.0, gt=0)
    filler_after_s: float = Field(default=0.7, gt=0)
    timeout_tool_s: float = Field(default=2.0, gt=0)

    # mock-bank (CORE-07). Pusty URL → FakeBankClient (jak knowledge fake).
    mock_bank_url: str = ""
    # Konsola logów admina: adres bramki głosowej dla /internal/logs; pusty = zakładka wyłączona.
    voice_gateway_url: str = ""
    gateway_token: SecretStr = Field(default=SecretStr(""), repr=False)
    # Ten sam sekret co MOCK_BANK_TOKEN po stronie mock-banku (REV-09: SecretStr).
    mock_bank_token: SecretStr = SecretStr("")

    # Konta (CORE-14).
    accounts_db_path: str = "data/bot-core-accounts.sqlite"
    conversations_db_path: str = "data/bot-core-conversations.sqlite"
    session_cookie_secure: bool = False
    session_idle_timeout_min_user: int = Field(default=30, gt=0)
    session_idle_timeout_min_admin: int = Field(default=15, gt=0)
    session_absolute_timeout_h_user: int = Field(default=12, gt=0)
    session_absolute_timeout_h_admin: int = Field(default=8, gt=0)
    login_max_attempts: int = Field(default=5, gt=0)
    login_lockout_min: int = Field(default=15, gt=0)
    login_max_attempts_ip: int = Field(default=20, gt=0)
    # Bootstrap przy pustej bazie (alias bez/z prefiksem). Lokalnie krótke OK; production ≥12.
    admin_login: str = Field(
        default="",
        validation_alias=AliasChoices("ADMIN_LOGIN", "BOT_CORE_ADMIN_LOGIN"),
    )
    admin_password: SecretStr = Field(
        default=SecretStr(""),
        validation_alias=AliasChoices("ADMIN_PASSWORD", "BOT_CORE_ADMIN_PASSWORD"),
    )
    bootstrap_admin_login: str = ""
    # Gotowy hash Argon2 — nigdy jawne hasło w env produkcyjnym.
    bootstrap_admin_password_hash: SecretStr = SecretStr("")

    # Retencja RODO (OPS-02 / D-108, D-123). 0 = bez TTL (zostaje limit FIFO magazynu).
    # Rozmowa obejmuje transkrypt i Debug; nagranie może wygasnąć wcześniej osobnym limitem.
    conversation_retention_days: int = Field(default=30, ge=0)
    # Zachowane dla kompatybilności konfiguracji eskalacji; rozmowy używają pola powyżej.
    retention_transcript_days: int = Field(default=90, ge=0)
    retention_recording_days: int = Field(default=30, ge=0)

    @model_validator(mode="after")
    def _filler_before_deadline(self) -> Self:
        if self.filler_after_s >= self.timeout_first_sentence_s:
            raise ValueError("filler_after_s must be lower than timeout_first_sentence_s")
        if self.filler_after_s >= self.chat_timeout_turn_s:
            raise ValueError("filler_after_s must be lower than chat_timeout_turn_s")
        return self


# Odpowiadający z LLM potrafi sam myśleć kilkanaście sekund, a przed nim idą jeszcze
# klasyfikacja, rewrite i Ragger; krótszy limit tury głosowej ucina poprawne odpowiedzi.
VOICE_TURN_WARN_BELOW_S = 30.0


def turn_limit_s(settings: Settings, channel: str) -> float:
    """Limit całej tury per kanał (D-115)."""
    return settings.chat_timeout_turn_s if channel == "text" else settings.timeout_first_sentence_s


def knowledge_limit_s(settings: Settings, channel: str) -> float:
    """Twardy limit wyszukiwania wiedzy per kanał (D-115)."""
    return settings.chat_timeout_knowledge_s if channel == "text" else settings.timeout_knowledge_s


def check_startup(settings: Settings, *, account_count: int | None = None) -> None:
    """Odmawia startu w konfiguracji, której nie obsługujemy bezpiecznie."""
    if settings.timeout_first_sentence_s < VOICE_TURN_WARN_BELOW_S:
        # Nie blokuje startu: właściciel może świadomie skrócić limit (np. w testach).
        logger.warning(
            "BOT_CORE_TIMEOUT_FIRST_SENTENCE_S=%s is below %s s: voice answers may time out",
            settings.timeout_first_sentence_s,
            VOICE_TURN_WARN_BELOW_S,
        )
    if settings.knowledge_client == "http":
        base_url = settings.ragger_base_url.strip()
        if not base_url or not settings.ragger_api_key.get_secret_value():
            raise RuntimeError(
                "BOT_CORE_KNOWLEDGE_CLIENT=http wymaga RAGGER_BASE_URL i RAGGER_API_KEY."
            )
        allowed = ("https://",) if settings.environment == "production" else ("https://", "http://")
        if not base_url.startswith(allowed):
            raise RuntimeError(
                "RAGGER_BASE_URL musi być adresem https:// (http:// tylko lokalnie)."
            )
    if settings.mock_bank_url and not settings.mock_bank_token.get_secret_value():
        raise RuntimeError(
            "BOT_CORE_MOCK_BANK_URL wymaga BOT_CORE_MOCK_BANK_TOKEN "
            "(ten sam sekret co MOCK_BANK_TOKEN)."
        )
    if settings.environment == "production":
        bootstrap_hash = bool(
            settings.bootstrap_admin_login
            and settings.bootstrap_admin_password_hash.get_secret_value()
        )
        bootstrap_admin = bool(
            settings.admin_login.strip() and settings.admin_password.get_secret_value()
        )
        if account_count == 0 and not bootstrap_hash and not bootstrap_admin:
            raise RuntimeError(
                "production wymaga co najmniej jednego konta SimplyBota "
                "albo ADMIN_LOGIN + ADMIN_PASSWORD "
                "albo BOOTSTRAP_ADMIN_LOGIN + BOOTSTRAP_ADMIN_PASSWORD_HASH (CORE-14, D-83)."
            )
