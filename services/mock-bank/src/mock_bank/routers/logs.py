"""Logi mock-banku dla konsoli admina; wyłącznie dla bot-core (token serwisowy)."""

from secrets import compare_digest
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request

from mock_bank.config import Settings
from mock_bank.dependencies import get_settings

router = APIRouter(prefix="/internal", tags=["logs"])


@router.get("/logs")
def internal_logs(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    authorization: Annotated[str, Header()] = "",
    level: str | None = None,
    q: str | None = None,
    conversation_id: str | None = None,
    request_id: str | None = None,
    limit: int = 200,
) -> dict[str, Any]:
    if not compare_digest(authorization.encode(), f"Bearer {settings.token}".encode()):
        raise HTTPException(status_code=401, detail="unauthorized")
    items = request.app.state.logs.query(
        limit=limit,
        level=level,
        q=q,
        conversation_id=conversation_id,
        request_id=request_id,
    )
    return {"items": items}
