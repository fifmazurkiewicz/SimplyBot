"""Punkt wejścia FastAPI dla bot-core.

Uruchomienie lokalne: `uv run --package bot-core uvicorn bot_core.main:app --port 8000`.
"""

from fastapi import FastAPI

SERVICE_NAME = "bot-core"


def create_app() -> FastAPI:
    app = FastAPI(title=SERVICE_NAME)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": SERVICE_NAME}

    return app


app = create_app()
