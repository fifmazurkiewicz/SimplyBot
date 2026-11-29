"""Router odczytu audit_log (podgląd dev/test; MB-02 rozszerzy filtry)."""

from typing import Annotated

from fastapi import APIRouter, Depends

from mock_bank.audit import list_audit
from mock_bank.config import Settings
from mock_bank.db import connection
from mock_bank.dependencies import get_settings, require_service_headers
from mock_bank.models import ToolResponse

router = APIRouter(prefix="/v1/audit", tags=["audit"])


@router.get("", response_model_exclude_none=True)
def read_audit(
    ctx: Annotated[tuple[str, str, str], Depends(require_service_headers)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ToolResponse:
    _, customer_id, _ = ctx
    with connection(settings) as conn:
        entries = list_audit(conn, customer_id=customer_id)
        return ToolResponse(ok=True, data={"entries": entries})
