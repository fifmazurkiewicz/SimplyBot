"""Narzędzie block_card — prepare i commit (A-01, A-02)."""

from __future__ import annotations

import sqlite3
from typing import Any

from mock_bank.config import Settings
from mock_bank.models import BlockMode, ToolResponse
from mock_bank.tools.confirm import Ctx, commit_confirmation, create_confirmation, fail

TOOL = "block_card"


def prepare_block_card(
    conn: sqlite3.Connection,
    settings: Settings,
    ctx: Ctx,
    *,
    card_ref: str,
    mode: BlockMode,
) -> ToolResponse:
    params = {"card_ref": card_ref, "mode": mode}
    card = conn.execute(
        "SELECT customer_id, card_type, last4, status FROM cards WHERE card_ref = ?",
        (card_ref,),
    ).fetchone()
    if card is None:
        return fail(conn, ctx, TOOL, "prepare", params, "not_found")
    if card["customer_id"] != ctx.customer_id:
        return fail(conn, ctx, TOOL, "prepare", params, "not_owner")
    if card["status"] in ("blocked", "temp_blocked"):
        return fail(conn, ctx, TOOL, "prepare", params, "invalid_state")

    effect = {
        "action": TOOL,
        "mode": mode,
        "card": {"card_type": str(card["card_type"]), "last4": str(card["last4"])},
    }
    return create_confirmation(conn, settings, ctx, TOOL, params, effect)


def commit_block_card(conn: sqlite3.Connection, ctx: Ctx, confirmation_id: str) -> ToolResponse:
    def apply(params: dict[str, Any]) -> ToolResponse:
        card = conn.execute(
            "SELECT status FROM cards WHERE card_ref = ? AND customer_id = ?",
            (params["card_ref"], ctx.customer_id),
        ).fetchone()
        if card is None:
            return ToolResponse(ok=False, error={"code": "not_found"})
        if card["status"] in ("blocked", "temp_blocked"):
            return ToolResponse(ok=False, error={"code": "invalid_state"})
        status = "blocked" if params["mode"] == "permanent" else "temp_blocked"
        conn.execute(
            "UPDATE cards SET status = ? WHERE card_ref = ? AND customer_id = ?",
            (status, params["card_ref"], ctx.customer_id),
        )
        return ToolResponse(
            ok=True,
            data={"card_ref": params["card_ref"], "status": status, "mode": params["mode"]},
        )

    return commit_confirmation(conn, ctx, TOOL, confirmation_id, apply)
