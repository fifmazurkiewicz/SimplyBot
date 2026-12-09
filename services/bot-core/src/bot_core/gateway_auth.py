"""Drugi składnik uwierzytelnienia na ścieżce głosowej (VA-10)."""

from secrets import compare_digest

from fastapi import HTTPException, Request

from bot_core.config import Settings


def require_gateway(request: Request) -> None:
    settings: Settings = request.app.state.settings
    expected = settings.gateway_token.get_secret_value()
    supplied = request.headers.getlist("x-gateway-token")
    if not expected and settings.environment != "production" and not supplied:
        return
    if (
        not expected
        or len(supplied) != 1
        or "origin" in request.headers
        or any(name.startswith("sec-fetch-") for name in request.headers)
        or not compare_digest(supplied[0].encode(), expected.encode())
    ):
        raise HTTPException(status_code=403, detail="gateway authentication required")
