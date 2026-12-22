"""Punkt wejścia FastAPI dla mock-bank.

Uruchomienie lokalne: `uv run --package mock-bank uvicorn mock_bank.main:app --port 8001`.
"""

import logbuffer
from fastapi import FastAPI

from mock_bank.config import Settings
from mock_bank.db import init_database
from mock_bank.routers import audit_router, confirmations, logs, tools

SERVICE_NAME = "mock-bank"


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings or Settings()
    init_database(resolved)

    app = FastAPI(title=SERVICE_NAME)
    app.state.settings = resolved
    app.state.logs = logbuffer.install()
    logbuffer.register_secrets([resolved.token])
    app.add_middleware(logbuffer.RequestContextMiddleware)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": SERVICE_NAME}

    app.include_router(tools.router)
    app.include_router(confirmations.router)
    app.include_router(audit_router.router)
    app.include_router(logs.router)

    return app


app = create_app()
