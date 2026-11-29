"""Punkt wejścia FastAPI dla bot-core.

Uruchomienie lokalne: `uv run --package bot-core uvicorn bot_core.main:app --port 8000`.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI

from bot_core.bank_client import BankClient, FakeBankClient, HttpBankClient
from bot_core.classifier import StubClassifier
from bot_core.config import Settings, check_startup
from bot_core.conversations import ConversationStore
from bot_core.flows import FlowEngine, FlowStateStore
from bot_core.knowledge import FakeKnowledgeClient, KnowledgeClient
from bot_core.persona import load_persona_catalog
from bot_core.routers import conversations, personas
from bot_core.turns import TurnDeps

SERVICE_NAME = "bot-core"


def _build_bank_client(settings: Settings, http: httpx.AsyncClient | None) -> BankClient:
    if not settings.mock_bank_url or http is None:
        return FakeBankClient()
    return HttpBankClient(
        http,
        base_url=settings.mock_bank_url,
        token=settings.mock_bank_token,
        timeout_s=settings.timeout_tool_s,
    )


def create_app(
    settings: Settings | None = None,
    *,
    knowledge_client: KnowledgeClient | None = None,
    bank_client: BankClient | None = None,
) -> FastAPI:
    settings = settings or Settings()
    check_startup(settings)
    personas_catalog = load_persona_catalog()

    knowledge = knowledge_client or FakeKnowledgeClient()
    classifier = StubClassifier()

    def _attach_flow(app: FastAPI, bank: BankClient) -> None:
        engine = FlowEngine(
            bank,
            FlowStateStore(),
            tool_timeout_s=settings.timeout_tool_s,
        )
        app.state.bank_client = bank
        app.state.flow_engine = engine
        app.state.turn_deps = TurnDeps(
            settings=settings,
            classifier=classifier,
            knowledge=knowledge,
            flow_engine=engine,
        )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        http: httpx.AsyncClient | None = None
        if settings.mock_bank_url and bank_client is None:
            http = httpx.AsyncClient()
            _attach_flow(app, _build_bank_client(settings, http))
        try:
            yield
        finally:
            if http is not None:
                await http.aclose()

    # Telemetria FastAPI jawnie bez eksportu: monitoring tylko po decyzji (AGENTS.md, SH-09).
    app = FastAPI(title=SERVICE_NAME, telemetry={"auto_configure": False}, lifespan=lifespan)
    app.state.store = ConversationStore()
    app.state.personas = personas_catalog
    _attach_flow(app, bank_client if bank_client is not None else FakeBankClient())
    app.include_router(conversations.router)
    app.include_router(personas.router)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": SERVICE_NAME}

    return app


app = create_app()
