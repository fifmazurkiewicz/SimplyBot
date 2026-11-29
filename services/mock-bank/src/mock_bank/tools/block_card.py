"""Narzędzie block_card — prepare i commit."""

from __future__ import annotations

import json
import secrets
import sqlite3
from datetime import UTC, datetime, timedelta
from typing import Any

from mock_bank.audit import append_audit
from mock_bank.config import Settings
from mock_bank.models import (
    BlockCardCommitData,
    BlockCardEffect,
    BlockCardPrepareData,
    BlockMode,
    CardStatus,
    ToolResponse,
)


def _get_card(conn: sqlite3.Connection, card_ref: str) -> sqlite3.Row | None:
    row = conn.execute(
        "SELECT card_ref, customer_id, card_type, last4, status FROM cards WHERE card_ref = ?",
        (card_ref,),
    ).fetchone()
    return row if row is None else row


def prepare_block_card(
    conn: sqlite3.Connection,
    settings: Settings,
    *,
    conversation_id: str,
    customer_id: str,
    card_ref: str,
    mode: BlockMode,
) -> ToolResponse:
    card = _get_card(conn, card_ref)
    mask_params = {"card_ref": card_ref, "mode": mode}

    if card is None:
        append_audit(
            conn,
            conversation_id=conversation_id,
            customer_id=customer_id,
            tool="block_card",
            phase="prepare",
            params=mask_params,
            outcome="not_found",
        )
        return ToolResponse(ok=False, error={"code": "not_found"})

    if card["customer_id"] != customer_id:
        append_audit(
            conn,
            conversation_id=conversation_id,
            customer_id=customer_id,
            tool="block_card",
            phase="prepare",
            params=mask_params,
            outcome="not_owner",
        )
        return ToolResponse(ok=False, error={"code": "not_owner"})

    if card["status"] in ("blocked", "temp_blocked"):
        append_audit(
            conn,
            conversation_id=conversation_id,
            customer_id=customer_id,
            tool="block_card",
            phase="prepare",
            params=mask_params,
            outcome="invalid_state",
        )
        return ToolResponse(ok=False, error={"code": "invalid_state"})

    confirmation_id = f"conf_{secrets.token_hex(8)}"
    expires_at = datetime.now(UTC) + timedelta(seconds=settings.confirmation_ttl_s)
    params = {"card_ref": card_ref, "mode": mode}
    conn.execute(
        """
        INSERT INTO confirmations (
            id, conversation_id, customer_id, tool_name, params_json,
            expires_at, status, result_json
        )
        VALUES (?, ?, ?, 'block_card', ?, ?, 'pending', NULL)
        """,
        (
            confirmation_id,
            conversation_id,
            customer_id,
            json.dumps(params),
            expires_at.isoformat(),
        ),
    )

    effect = BlockCardEffect(
        mode=mode,
        card={"card_type": str(card["card_type"]), "last4": str(card["last4"])},
    )
    data = BlockCardPrepareData(confirmation_id=confirmation_id, effect=effect)

    append_audit(
        conn,
        conversation_id=conversation_id,
        customer_id=customer_id,
        tool="block_card",
        phase="prepare",
        params=mask_params,
        outcome="ok",
    )
    return ToolResponse(ok=True, data=data.model_dump())


def _parse_expires(expires_at: str) -> datetime:
    return datetime.fromisoformat(expires_at)


def commit_block_card(
    conn: sqlite3.Connection,
    settings: Settings,
    *,
    conversation_id: str,
    customer_id: str,
    confirmation_id: str,
) -> ToolResponse:
    row = conn.execute("SELECT * FROM confirmations WHERE id = ?", (confirmation_id,)).fetchone()
    mask_params = {"confirmation_id": confirmation_id}

    if row is None:
        append_audit(
            conn,
            conversation_id=conversation_id,
            customer_id=customer_id,
            tool="block_card",
            phase="commit",
            params=mask_params,
            outcome="not_found",
        )
        return ToolResponse(ok=False, error={"code": "not_found"})

    if row["customer_id"] != customer_id or row["conversation_id"] != conversation_id:
        append_audit(
            conn,
            conversation_id=conversation_id,
            customer_id=customer_id,
            tool="block_card",
            phase="commit",
            params=mask_params,
            outcome="not_owner",
        )
        return ToolResponse(ok=False, error={"code": "not_owner"})

    if row["status"] == "committed":
        result = json.loads(row["result_json"] or "{}")
        return ToolResponse(ok=True, data=result)

    expires = _parse_expires(row["expires_at"])
    now = datetime.now(UTC)
    if row["status"] == "pending" and now > expires:
        conn.execute(
            "UPDATE confirmations SET status = 'expired' WHERE id = ?",
            (confirmation_id,),
        )
        append_audit(
            conn,
            conversation_id=conversation_id,
            customer_id=customer_id,
            tool="block_card",
            phase="commit",
            params=mask_params,
            outcome="confirmation_expired",
        )
        return ToolResponse(ok=False, error={"code": "confirmation_expired"})

    if row["status"] != "pending":
        append_audit(
            conn,
            conversation_id=conversation_id,
            customer_id=customer_id,
            tool="block_card",
            phase="commit",
            params=mask_params,
            outcome="confirmation_expired",
        )
        return ToolResponse(ok=False, error={"code": "confirmation_expired"})

    params: dict[str, Any] = json.loads(row["params_json"])
    card_ref = params["card_ref"]
    mode = params["mode"]
    card = _get_card(conn, card_ref)
    if card is None:
        return ToolResponse(ok=False, error={"code": "not_found"})

    new_status: CardStatus = "blocked" if mode == "permanent" else "temp_blocked"
    conn.execute(
        "UPDATE cards SET status = ? WHERE card_ref = ?",
        (new_status, card_ref),
    )

    commit_mode: BlockMode = mode if mode in ("permanent", "temporary") else "permanent"
    commit_data = BlockCardCommitData(
        card_ref=card_ref,
        status=new_status,
        mode=commit_mode,
    )
    result_json = commit_data.model_dump()
    conn.execute(
        """
        UPDATE confirmations SET status = 'committed', result_json = ?
        WHERE id = ?
        """,
        (json.dumps(result_json), confirmation_id),
    )

    append_audit(
        conn,
        conversation_id=conversation_id,
        customer_id=customer_id,
        tool="block_card",
        phase="commit",
        params={"card_ref": card_ref, "mode": mode},
        outcome="ok",
    )
    _ = settings  # rezerwa na timeout policy w przyszłości
    return ToolResponse(ok=True, data=result_json)


def get_confirmation(
    conn: sqlite3.Connection,
    *,
    confirmation_id: str,
    customer_id: str,
) -> ToolResponse:
    row = conn.execute("SELECT * FROM confirmations WHERE id = ?", (confirmation_id,)).fetchone()
    if row is None:
        return ToolResponse(ok=False, error={"code": "not_found"})
    if row["customer_id"] != customer_id:
        return ToolResponse(ok=False, error={"code": "not_owner"})

    status = row["status"]
    if status == "pending":
        expires = _parse_expires(row["expires_at"])
        if datetime.now(UTC) > expires:
            conn.execute(
                "UPDATE confirmations SET status = 'expired' WHERE id = ?",
                (confirmation_id,),
            )
            status = "expired"

    payload: dict[str, Any] = {
        "confirmation_id": confirmation_id,
        "status": status,
        "tool": row["tool_name"],
    }
    if row["result_json"]:
        payload["result"] = json.loads(row["result_json"])

    return ToolResponse(ok=True, data=payload)
