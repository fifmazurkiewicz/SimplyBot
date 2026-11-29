"""Odczyt zgłoszeń eskalacji (dev/test; UI admina → CORE-12)."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request

from bot_core.config import Settings
from bot_core.escalation import EscalationStore

router = APIRouter(prefix="/v1/escalations", tags=["escalations"])


def get_escalation_store(request: Request) -> EscalationStore:
    store: EscalationStore = request.app.state.escalation_store
    return store


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


@router.get("")
def list_escalations(
    store: Annotated[EscalationStore, Depends(get_escalation_store)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    # REV-001: tylko local/test (D-83); production i tak nie wstaje (check_startup).
    if settings.environment not in ("local", "test"):
        raise HTTPException(status_code=404, detail="not found")
    return {"escalations": [item.as_dict() for item in store.all()]}
