"""Router narzędzi POST /v1/tools/{name} i prepare/commit."""

from typing import Annotated

from fastapi import APIRouter, Depends

from mock_bank.config import Settings
from mock_bank.db import connection
from mock_bank.dependencies import get_settings, require_service_headers
from mock_bank.models import BlockCardCommitRequest, BlockCardPrepareRequest, ToolResponse
from mock_bank.tools.block_card import commit_block_card, prepare_block_card
from mock_bank.tools.list_cards import list_cards

router = APIRouter(prefix="/v1/tools", tags=["tools"])


@router.post("/list_cards", response_model_exclude_none=True)
def post_list_cards(
    ctx: Annotated[tuple[str, str, str], Depends(require_service_headers)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ToolResponse:
    conversation_id, customer_id, _ = ctx
    with connection(settings) as conn:
        return list_cards(conn, conversation_id=conversation_id, customer_id=customer_id)


@router.post("/block_card/prepare", response_model_exclude_none=True)
def post_block_card_prepare(
    body: BlockCardPrepareRequest,
    ctx: Annotated[tuple[str, str, str], Depends(require_service_headers)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ToolResponse:
    conversation_id, customer_id, _ = ctx
    with connection(settings) as conn:
        return prepare_block_card(
            conn,
            settings,
            conversation_id=conversation_id,
            customer_id=customer_id,
            card_ref=body.card_ref,
            mode=body.mode,
        )


@router.post("/block_card/commit", response_model_exclude_none=True)
def post_block_card_commit(
    body: BlockCardCommitRequest,
    ctx: Annotated[tuple[str, str, str], Depends(require_service_headers)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ToolResponse:
    conversation_id, customer_id, _ = ctx
    with connection(settings) as conn:
        return commit_block_card(
            conn,
            settings,
            conversation_id=conversation_id,
            customer_id=customer_id,
            confirmation_id=body.confirmation_id,
        )
