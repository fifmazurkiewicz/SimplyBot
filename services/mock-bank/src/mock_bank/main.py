"""Punkt wejścia FastAPI dla mock-bank.

Uruchomienie lokalne: `uv run --package mock-bank uvicorn mock_bank.main:app --port 8001`.
"""

from fastapi import FastAPI

SERVICE_NAME = "mock-bank"


def create_app() -> FastAPI:
    app = FastAPI(title=SERVICE_NAME)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": SERVICE_NAME}

    return app


app = create_app()
