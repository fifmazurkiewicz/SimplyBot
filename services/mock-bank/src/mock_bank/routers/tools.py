"""Router narzędzi POST /v1/tools/{name} i prepare/commit."""

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends

from mock_bank.config import Settings
from mock_bank.db import connection
from mock_bank.dependencies import get_settings, require_service_headers
from mock_bank.models import (
    AccountRefRequest,
    BlockCardCommitRequest,
    BlockCardPrepareRequest,
    FindTransactionsRequest,
    ListTransactionsRequest,
    ProtectiveLockPrepareRequest,
    SendPasswordResetPrepareRequest,
    ToolResponse,
)
from mock_bank.tools import access, accounts, block_card, protective_lock
from mock_bank.tools.confirm import Ctx
from mock_bank.tools.list_cards import list_cards

router = APIRouter(prefix="/v1/tools", tags=["tools"])

Headers = Annotated[tuple[str, str, str], Depends(require_service_headers)]
Config = Annotated[Settings, Depends(get_settings)]


def _run(headers: Headers, settings: Settings, call: Callable[..., ToolResponse]) -> ToolResponse:
    conversation_id, customer_id, _ = headers
    with connection(settings) as conn:
        return call(conn, Ctx(conversation_id, customer_id))


@router.post("/list_cards", response_model_exclude_none=True)
def post_list_cards(headers: Headers, settings: Config) -> ToolResponse:
    conversation_id, customer_id, _ = headers
    with connection(settings) as conn:
        return list_cards(conn, conversation_id=conversation_id, customer_id=customer_id)


@router.post("/block_card/prepare", response_model_exclude_none=True)
def post_block_card_prepare(
    body: BlockCardPrepareRequest, headers: Headers, settings: Config
) -> ToolResponse:
    return _run(
        headers,
        settings,
        lambda conn, ctx: block_card.prepare_block_card(
            conn, settings, ctx, card_ref=body.card_ref, mode=body.mode
        ),
    )


@router.post("/block_card/commit", response_model_exclude_none=True)
def post_block_card_commit(
    body: BlockCardCommitRequest, headers: Headers, settings: Config
) -> ToolResponse:
    return _run(
        headers,
        settings,
        lambda conn, ctx: block_card.commit_block_card(conn, ctx, body.confirmation_id),
    )


@router.post("/list_accounts", response_model_exclude_none=True)
def post_list_accounts(headers: Headers, settings: Config) -> ToolResponse:
    return _run(headers, settings, accounts.list_accounts)


@router.post("/get_balance", response_model_exclude_none=True)
def post_get_balance(body: AccountRefRequest, headers: Headers, settings: Config) -> ToolResponse:
    return _run(
        headers,
        settings,
        lambda conn, ctx: accounts.get_balance(conn, ctx, account_ref=body.account_ref),
    )


@router.post("/list_transactions", response_model_exclude_none=True)
def post_list_transactions(
    body: ListTransactionsRequest, headers: Headers, settings: Config
) -> ToolResponse:
    return _run(
        headers,
        settings,
        lambda conn, ctx: accounts.list_transactions(
            conn, ctx, account_ref=body.account_ref, limit=body.limit
        ),
    )


@router.post("/find_transactions", response_model_exclude_none=True)
def post_find_transactions(
    body: FindTransactionsRequest, headers: Headers, settings: Config
) -> ToolResponse:
    return _run(
        headers,
        settings,
        lambda conn, ctx: accounts.find_transactions(
            conn,
            ctx,
            account_ref=body.account_ref,
            amount_minor=body.amount_minor,
            counterparty=body.counterparty,
            limit=body.limit,
        ),
    )


@router.post("/get_access_status", response_model_exclude_none=True)
def post_get_access_status(headers: Headers, settings: Config) -> ToolResponse:
    return _run(headers, settings, access.get_access_status)


@router.post("/unlock_access/prepare", response_model_exclude_none=True)
def post_unlock_access_prepare(headers: Headers, settings: Config) -> ToolResponse:
    return _run(
        headers, settings, lambda conn, ctx: access.prepare_unlock_access(conn, settings, ctx)
    )


@router.post("/unlock_access/commit", response_model_exclude_none=True)
def post_unlock_access_commit(
    body: BlockCardCommitRequest, headers: Headers, settings: Config
) -> ToolResponse:
    return _run(
        headers,
        settings,
        lambda conn, ctx: access.commit_unlock_access(conn, ctx, body.confirmation_id),
    )


@router.post("/send_password_reset/prepare", response_model_exclude_none=True)
def post_send_password_reset_prepare(
    body: SendPasswordResetPrepareRequest, headers: Headers, settings: Config
) -> ToolResponse:
    return _run(
        headers,
        settings,
        lambda conn, ctx: access.prepare_send_password_reset(
            conn, settings, ctx, channel=body.channel
        ),
    )


@router.post("/send_password_reset/commit", response_model_exclude_none=True)
def post_send_password_reset_commit(
    body: BlockCardCommitRequest, headers: Headers, settings: Config
) -> ToolResponse:
    return _run(
        headers,
        settings,
        lambda conn, ctx: access.commit_send_password_reset(conn, ctx, body.confirmation_id),
    )


@router.post("/protective_lock/prepare", response_model_exclude_none=True)
def post_protective_lock_prepare(
    body: ProtectiveLockPrepareRequest, headers: Headers, settings: Config
) -> ToolResponse:
    return _run(
        headers,
        settings,
        lambda conn, ctx: protective_lock.prepare_protective_lock(
            conn,
            settings,
            ctx,
            reason=body.reason,
            transaction_ref=body.transaction_ref,
            card_ref=body.card_ref,
        ),
    )


@router.post("/protective_lock/commit", response_model_exclude_none=True)
def post_protective_lock_commit(
    body: BlockCardCommitRequest, headers: Headers, settings: Config
) -> ToolResponse:
    return _run(
        headers,
        settings,
        lambda conn, ctx: protective_lock.commit_protective_lock(conn, ctx, body.confirmation_id),
    )
