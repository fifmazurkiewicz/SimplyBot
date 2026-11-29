"""Odczyt zgłoszeń eskalacji — tylko admin (CORE-14; UI admina → CORE-12)."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request

from bot_core.accounts.deps import require_admin
from bot_core.accounts.store import Account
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
    _admin: Annotated[Account, Depends(require_admin)],
) -> dict[str, Any]:
    # DEV: lokalny podgląd; production i tak wymaga kont. Poza local/test → 404.
    if settings.environment not in ("local", "test"):
        raise HTTPException(status_code=404, detail="not found")
    return {"escalations": [item.as_dict() for item in store.all()]}
