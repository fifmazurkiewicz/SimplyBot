"""Punkt wejścia FastAPI dla bot-core.

Uruchomienie lokalne: `uv run --package bot-core uvicorn bot_core.main:app --port 8000`.
"""

from fastapi import FastAPI

from bot_core.classifier import IntentClassifier
from bot_core.config import Settings, check_startup
from bot_core.conversations import ConversationStore
from bot_core.knowledge import FakeKnowledgeClient, KnowledgeClient
from bot_core.llm_classifier import create_classifier
from bot_core.routers import conversations
from bot_core.turns import TurnDeps

SERVICE_NAME = "bot-core"


def create_app(
    settings: Settings | None = None,
    *,
    knowledge_client: KnowledgeClient | None = None,
    classifier: IntentClassifier | None = None,
) -> FastAPI:
    settings = settings or Settings()
    check_startup(settings)

    # Telemetria FastAPI jawnie bez eksportu: monitoring tylko po decyzji (AGENTS.md, SH-09).
    app = FastAPI(title=SERVICE_NAME, telemetry={"auto_configure": False})
    app.state.store = ConversationStore()
    app.state.turn_deps = TurnDeps(
        settings=settings,
        classifier=classifier or create_classifier(settings),
        knowledge=knowledge_client or FakeKnowledgeClient(),
    )
    app.include_router(conversations.router)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": SERVICE_NAME}

    return app


app = create_app()
