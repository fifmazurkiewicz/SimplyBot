"""Punkt wejścia FastAPI dla bot-core.

Uruchomienie lokalne:
`uv run --package bot-core uvicorn bot_core.main:create_app --factory --port 8000`.
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Literal

import httpx
import logbuffer
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import SecretStr

from bot_core.accounts.rate_limit import LoginRateLimiter
from bot_core.accounts.router import router as accounts_router
from bot_core.accounts.store import AccountStore
from bot_core.analyze_reindex import AnalyzeReindexClient, FakeAnalyzeReindex
from bot_core.answer import KnowledgeAnswerer
from bot_core.app_settings import AppSettingsStore
from bot_core.bank_client import BankClient, FakeBankClient, HttpBankClient
from bot_core.bot_profile.account_voice import AccountVoiceStore
from bot_core.bot_profile.store import BotProfileStore
from bot_core.classifier import IntentClassifier
from bot_core.config import Settings, check_startup
from bot_core.conversations import Conversation, ConversationStore
from bot_core.debug_trace import RecordingBankClient
from bot_core.doc_groups import DocGroupStore
from bot_core.escalation import EscalationStore
from bot_core.flows import FlowEngine, FlowStateStore
from bot_core.group_documents import FakeGroupDocuments, GroupDocumentsClient
from bot_core.intent_classifier import PROMPT, create_classifier, create_openrouter_client
from bot_core.knowledge import FakeKnowledgeClient, KnowledgeClient
from bot_core.log_sources import LogSources, Upstream
from bot_core.logging_redaction import install_log_redaction
from bot_core.openrouter import ProcessSpendBudget
from bot_core.persona import load_persona_catalog
from bot_core.query_rewrite import QueryRewriter
from bot_core.ragger_client import HttpRaggerClient, RaggerClient
from bot_core.retention import apply_retention
from bot_core.routers import (
    admin_conversations,
    admin_logs,
    admin_settings,
    analyze_reindex,
    bot_profiles,
    conversations,
    doc_groups,
    escalations,
    group_documents,
    personas,
    voice_live,
    voice_settings,
)
from bot_core.tracing import Tracer, create_tracer
from bot_core.turns import TurnDeps

SERVICE_NAME = "bot-core"
RETENTION_PURGE_INTERVAL_S = 60 * 60
# Po tym czasie strumień logów się kończy i przeglądarka łączy się ponownie.
LOG_STREAM_MAX_S = 300.0


async def _retention_loop(app: FastAPI) -> None:
    """Okresowo egzekwuje TTL także wtedy, gdy aplikacja nie obsługuje żądań."""
    while True:
        await asyncio.sleep(RETENTION_PURGE_INTERVAL_S)
        apply_retention(
            app.state.store,
            app.state.escalation_store,
            app.state.settings,
            flow_store=app.state.flow_engine.store,
        )


def _build_bank_client(settings: Settings, http: httpx.AsyncClient | None) -> BankClient:
    if not settings.mock_bank_url or http is None:
        return FakeBankClient()
    return HttpBankClient(
        http,
        base_url=settings.mock_bank_url,
        token=settings.mock_bank_token.get_secret_value(),
        timeout_s=settings.timeout_tool_s,
    )


def _build_knowledge_client(settings: Settings, http: httpx.AsyncClient | None) -> KnowledgeClient:
    if settings.knowledge_client != "http" or http is None:
        return FakeKnowledgeClient()
    return HttpRaggerClient(
        http, search_timeout_s=max(settings.timeout_knowledge_s, settings.chat_timeout_knowledge_s)
    )


def _configured_secrets(settings: Settings) -> list[str]:
    return [
        value.get_secret_value()
        for value in (getattr(settings, name) for name in type(settings).model_fields)
        if isinstance(value, SecretStr)
    ]


def _bootstrap_admin_if_needed(settings: Settings, accounts: AccountStore) -> None:
    if accounts.count() > 0:
        return
    admin_login = settings.admin_login.strip()
    admin_password = settings.admin_password.get_secret_value()
    if admin_login and admin_password:
        # Skip ≥12 tylko lokalnie. W production słabe hasło → ValueError (bez treści hasła).
        accounts.create_account(
            admin_login,
            admin_password,
            "admin",
            skip_password_policy=settings.environment != "production",
        )
        return
    login = settings.bootstrap_admin_login.strip()
    password_hash = settings.bootstrap_admin_password_hash.get_secret_value().strip()
    if not login or not password_hash:
        return
    accounts.create_account(
        login,
        password="",
        role="admin",
        must_change_password=True,
        password_hash=password_hash,
    )


def create_app(
    settings: Settings | None = None,
    *,
    knowledge_client: KnowledgeClient | None = None,
    classifier: IntentClassifier | None = None,
    bank_client: BankClient | None = None,
    answerer: KnowledgeAnswerer | None = None,
    tracer: Tracer | None = None,
    group_documents_client: GroupDocumentsClient | None = None,
) -> FastAPI:
    settings = settings or Settings()
    if settings.accounts_db_path != ":memory:":
        Path(settings.accounts_db_path).parent.mkdir(parents=True, exist_ok=True)
    accounts = AccountStore(settings.accounts_db_path)
    app_settings = AppSettingsStore(settings.accounts_db_path)
    bot_profile_store = BotProfileStore(settings.accounts_db_path)
    _bootstrap_admin_if_needed(settings, accounts)
    check_startup(settings, account_count=accounts.count())
    install_log_redaction()
    log_buffer = logbuffer.install()
    logbuffer.register_secrets(_configured_secrets(settings))
    personas_catalog = load_persona_catalog()

    owned_ragger_http: httpx.AsyncClient | None = None
    owned_upload_http: httpx.AsyncClient | None = None
    ragger: RaggerClient | None = None
    if knowledge_client is not None:
        knowledge: KnowledgeClient = knowledge_client
    elif settings.knowledge_client == "http":
        key = settings.ragger_api_key.get_secret_value()
        owned_ragger_http = httpx.AsyncClient(
            base_url=settings.ragger_base_url.strip(),
            # Live Ragger: Bearer (OpenAPI ApiKeyBearer); X-API-Key kept for older AUTH-06.
            headers={"Authorization": f"Bearer {key}", "X-API-Key": key},
        )
        upload_key = settings.ragger_upload_api_key.get_secret_value()
        if upload_key:
            # check_startup już wymusiło https:// w produkcji dla RAGGER_BASE_URL.
            owned_upload_http = httpx.AsyncClient(
                base_url=settings.ragger_base_url.strip(),
                headers={"Authorization": f"Bearer {upload_key}", "X-API-Key": upload_key},
            )
        ragger = HttpRaggerClient(
            owned_ragger_http,
            upload_http=owned_upload_http,
            search_timeout_s=max(settings.timeout_knowledge_s, settings.chat_timeout_knowledge_s),
            documents_timeout_s=30.0,
        )
        knowledge = ragger
    else:
        knowledge = FakeKnowledgeClient()
    if group_documents_client is not None:
        documents: GroupDocumentsClient = group_documents_client
    elif ragger is not None:
        documents = ragger
    else:
        documents = FakeGroupDocuments()
    analyze: AnalyzeReindexClient = ragger if ragger is not None else FakeAnalyzeReindex()
    spend = ProcessSpendBudget(settings.openrouter_daily_spend_limit_usd)
    classifier = classifier or create_classifier(settings, budget=spend)

    def _prompt_for_channel(channel: Literal["text", "voice"]) -> str:
        return app_settings.get_prompt(channel)[0]

    if answerer is None and settings.classifier_backend == "openrouter":
        answerer = KnowledgeAnswerer(
            create_openrouter_client(
                settings,
                timeout=max(settings.timeout_first_sentence_s, settings.chat_timeout_turn_s),
                budget=spend,
            ),
            prompt_lookup=_prompt_for_channel,
            voice_model=settings.voice_answer_model,
            max_docs=settings.answer_max_docs,
            max_context_chars=settings.answer_max_context_chars,
        )
    query_rewriter: QueryRewriter | None = None
    if settings.classifier_backend == "openrouter" and settings.query_rewrite_enabled:
        query_rewriter = QueryRewriter(
            create_openrouter_client(
                settings, timeout=settings.query_rewrite_timeout_s, budget=spend
            ),
            model=settings.query_rewrite_model,
            timeout_s=settings.query_rewrite_timeout_s,
        )
    tracer = tracer or create_tracer(settings, PROMPT)  # Langfuse: wyłączony bez kluczy
    classifier = tracer.wrap_classifier(classifier)
    knowledge = tracer.wrap_knowledge(knowledge)

    # REV-07: przy URL od razu HttpBankClient (nie czekać na lifespan).
    owned_http: httpx.AsyncClient | None = None
    if bank_client is not None:
        resolved_bank: BankClient = bank_client
    elif settings.mock_bank_url:
        owned_http = httpx.AsyncClient()
        resolved_bank = _build_bank_client(settings, owned_http)
    else:
        resolved_bank = FakeBankClient()

    def _voice_prompt_for(conversation: Conversation) -> str | None:
        if conversation.channel != "voice" or not conversation.profile_id:
            return None
        profile = bot_profile_store.catalog().get(conversation.profile_id)
        if profile is None:
            return None
        return profile.voice_prompt

    doc_group_store = DocGroupStore(settings.accounts_db_path)

    def _group_access(owner_account_id: str, group_id: str) -> bool:
        owner = accounts.get_by_id(owner_account_id)
        return owner is not None and doc_group_store.can_search(owner, group_id)

    def _attach_flow(app: FastAPI, bank: BankClient, escalation_store: EscalationStore) -> None:
        # D-105: RecordingBankClient tylko dla FlowEngine; app.state.bank_client = realny klient.
        recorded_bank: BankClient = RecordingBankClient(bank)
        engine = FlowEngine(
            recorded_bank,
            FlowStateStore(),
            tool_timeout_s=settings.timeout_tool_s,
        )
        app.state.bank_client = bank
        app.state.flow_engine = engine
        app.state.escalation_store = escalation_store
        app.state.turn_deps = TurnDeps(
            settings=settings,
            classifier=classifier,
            knowledge=knowledge,
            flow_engine=engine,
            escalation_store=escalation_store,
            answerer=answerer,
            tracer=tracer,
            voice_system_prompt=_voice_prompt_for,
            query_rewriter=query_rewriter,
            group_access=_group_access,
        )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        retention_task = asyncio.create_task(_retention_loop(app))
        try:
            yield
        finally:
            retention_task.cancel()
            with suppress(asyncio.CancelledError):
                await retention_task
            app.state.store.close()
            await asyncio.to_thread(tracer.shutdown, 3.0)
            await owned_logs_http.aclose()
            if owned_http is not None:
                await owned_http.aclose()
            if owned_ragger_http is not None:
                await owned_ragger_http.aclose()
            if owned_upload_http is not None:
                await owned_upload_http.aclose()

    # Telemetria FastAPI jawnie bez eksportu.
    app = FastAPI(title=SERVICE_NAME, telemetry={"auto_configure": False}, lifespan=lifespan)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, exc: RequestValidationError) -> JSONResponse:
        # Validation input/context can contain passwords or user content.
        return JSONResponse(
            status_code=422,
            content={
                "detail": [
                    {"loc": error["loc"], "type": error["type"], "msg": "Invalid request value"}
                    for error in exc.errors()
                ]
            },
        )

    app.state.settings = settings
    app.state.accounts = accounts
    app.state.app_settings = app_settings
    app.state.bot_profiles = bot_profile_store
    app.state.account_voice = AccountVoiceStore(settings.accounts_db_path)
    app.state.login_limiter = LoginRateLimiter(
        settings.accounts_db_path,
        max_attempts=settings.login_max_attempts,
        lockout_minutes=settings.login_lockout_min,
    )
    app.state.login_limiter_ip = LoginRateLimiter(
        settings.accounts_db_path,
        max_attempts=settings.login_max_attempts_ip,
        lockout_minutes=settings.login_lockout_min,
    )
    conversation_store = ConversationStore(settings.conversations_db_path)
    # D-123: purge przy starcie, niezależnie od pierwszego żądania HTTP.
    conversation_store.purge_expired(
        transcript_days=settings.conversation_retention_days,
        recording_days=settings.retention_recording_days,
    )
    app.state.store = conversation_store
    app.state.personas = personas_catalog
    app.state.group_documents = documents
    app.state.analyze_reindex = analyze
    app.state.doc_groups = doc_group_store
    escalation_store = EscalationStore()
    _attach_flow(app, resolved_bank, escalation_store)
    log_upstreams: dict[str, Upstream] = {}
    owned_logs_http = httpx.AsyncClient()
    if settings.voice_gateway_url:
        gateway_token = settings.gateway_token.get_secret_value()
        log_upstreams["voice-gateway"] = Upstream(
            f"{settings.voice_gateway_url.rstrip('/')}/internal/logs",
            {"X-Gateway-Token": gateway_token} if gateway_token else {},
            owned_logs_http,
        )
    if settings.mock_bank_url:
        log_upstreams["mock-bank"] = Upstream(
            f"{settings.mock_bank_url.rstrip('/')}/internal/logs",
            {"Authorization": f"Bearer {settings.mock_bank_token.get_secret_value()}"},
            owned_logs_http,
        )
    if owned_ragger_http is not None:
        # Ten sam klucz co do wyszukiwania; Ragger wymaga dodatkowo scope `logs`.
        log_upstreams["ragger"] = Upstream("/v1/admin/logs", http=owned_ragger_http)
    app.state.log_sources = LogSources(log_buffer, log_upstreams)
    app.state.log_stream_max_s = LOG_STREAM_MAX_S
    app.add_middleware(logbuffer.RequestContextMiddleware)
    app.include_router(admin_logs.router)
    app.include_router(accounts_router)
    app.include_router(conversations.router)
    app.include_router(admin_conversations.router)
    app.include_router(admin_settings.router)
    app.include_router(bot_profiles.router)
    app.include_router(voice_settings.router)
    app.include_router(voice_live.router)
    app.include_router(group_documents.router)
    app.include_router(analyze_reindex.router)
    app.include_router(doc_groups.router)
    app.include_router(escalations.router)
    app.include_router(personas.router)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": SERVICE_NAME}

    return app
