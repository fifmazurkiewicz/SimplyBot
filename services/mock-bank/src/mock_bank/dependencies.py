"""Nagłówki serwisowe i wstrzykiwanie ustawień."""

from __future__ import annotations

from typing import Annotated, cast

from fastapi import Depends, Header, HTTPException, Request

from mock_bank.config import Settings


def get_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def require_service_headers(
    settings: Annotated[Settings, Depends(get_settings)],
    authorization: Annotated[str | None, Header()] = None,
    x_conversation_id: Annotated[str | None, Header(alias="X-Conversation-Id")] = None,
    x_persona_id: Annotated[str | None, Header(alias="X-Persona-Id")] = None,
) -> tuple[str, str, str]:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="unauthorized")
    token = authorization.removeprefix("Bearer ").strip()
    if token != settings.token:
        raise HTTPException(status_code=401, detail="unauthorized")
    if not x_conversation_id or not x_persona_id:
        raise HTTPException(status_code=400, detail="missing conversation or persona header")
    return x_conversation_id, x_persona_id, token
