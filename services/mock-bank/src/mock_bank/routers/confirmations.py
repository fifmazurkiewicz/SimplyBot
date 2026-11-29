"""Router GET /v1/confirmations/{id}."""

from typing import Annotated

from fastapi import APIRouter, Depends

from mock_bank.config import Settings
from mock_bank.db import connection
from mock_bank.dependencies import get_settings, require_service_headers
from mock_bank.models import ToolResponse
from mock_bank.tools.block_card import get_confirmation

router = APIRouter(prefix="/v1/confirmations", tags=["confirmations"])


@router.get("/{confirmation_id}", response_model_exclude_none=True)
def read_confirmation(
    confirmation_id: str,
    ctx: Annotated[tuple[str, str, str], Depends(require_service_headers)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ToolResponse:
    _, customer_id, _ = ctx
    with connection(settings) as conn:
        return get_confirmation(
            conn,
            confirmation_id=confirmation_id,
            customer_id=customer_id,
        )
