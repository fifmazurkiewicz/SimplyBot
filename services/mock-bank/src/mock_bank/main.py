"""Punkt wejścia FastAPI dla mock-bank.

Uruchomienie lokalne: `uv run --package mock-bank uvicorn mock_bank.main:app --port 8001`.
"""

from fastapi import FastAPI

from mock_bank.config import Settings
from mock_bank.db import init_database
from mock_bank.monitoring import init_monitoring
from mock_bank.routers import audit_router, confirmations, tools

SERVICE_NAME = "mock-bank"


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings or Settings()
    init_monitoring(
        SERVICE_NAME,
        dsn=resolved.sentry_dsn.get_secret_value(),
        environment=resolved.environment,
        release=resolved.sentry_release,
    )
    init_database(resolved)

    app = FastAPI(title=SERVICE_NAME)
    app.state.settings = resolved

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": SERVICE_NAME}

    app.include_router(tools.router)
    app.include_router(confirmations.router)
    app.include_router(audit_router.router)

    return app


app = create_app()
