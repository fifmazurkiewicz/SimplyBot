"""Wspólny mechanizm prepare/commit: potwierdzenia, TTL, idempotencja (ADR 0001 §4)."""

from __future__ import annotations

import json
import secrets
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from mock_bank.audit import append_audit
from mock_bank.config import Settings
from mock_bank.models import ToolResponse


@dataclass(frozen=True)
class Ctx:
    conversation_id: str
    customer_id: str


def audit(
    conn: sqlite3.Connection,
    ctx: Ctx,
    tool: str,
    phase: str,
    params: dict[str, Any],
    outcome: str,
) -> None:
    append_audit(
        conn,
        conversation_id=ctx.conversation_id,
        customer_id=ctx.customer_id,
        tool=tool,
        phase=phase,
        params=params,
        outcome=outcome,
    )


def fail(
    conn: sqlite3.Connection,
    ctx: Ctx,
    tool: str,
    phase: str,
    params: dict[str, Any],
    code: str,
) -> ToolResponse:
    """Zapisuje odmowę w audycie i zwraca błąd kontraktu."""
    audit(conn, ctx, tool, phase, params, code)
    return ToolResponse(ok=False, error={"code": code})


def create_confirmation(
    conn: sqlite3.Connection,
    settings: Settings,
    ctx: Ctx,
    tool: str,
    params: dict[str, Any],
    effect: dict[str, Any],
) -> ToolResponse:
    """Zapisuje potwierdzenie `pending` i zwraca `{confirmation_id, effect}`."""
    confirmation_id = f"conf_{secrets.token_hex(8)}"
    expires_at = datetime.now(UTC) + timedelta(seconds=settings.confirmation_ttl_s)
    conn.execute(
        """
        INSERT INTO confirmations (
            id, conversation_id, customer_id, tool_name, params_json,
            expires_at, status, result_json
        )
        VALUES (?, ?, ?, ?, ?, ?, 'pending', NULL)
        """,
        (
            confirmation_id,
            ctx.conversation_id,
            ctx.customer_id,
            tool,
            json.dumps(params),
            expires_at.isoformat(),
        ),
    )
    audit(conn, ctx, tool, "prepare", params, "ok")
    return ToolResponse(ok=True, data={"confirmation_id": confirmation_id, "effect": effect})


def commit_confirmation(
    conn: sqlite3.Connection,
    ctx: Ctx,
    tool: str,
    confirmation_id: str,
    apply: Callable[[dict[str, Any]], ToolResponse],
) -> ToolResponse:
    """Wykonuje `apply(params)` raz; powtórny commit zwraca zapisany wynik."""
    # Serialize consumption before reading pending; a second caller sees the saved result.
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    audit_params = {"confirmation_id": confirmation_id}
    row = conn.execute("SELECT * FROM confirmations WHERE id = ?", (confirmation_id,)).fetchone()

    if row is None or row["tool_name"] != tool:
        return fail(conn, ctx, tool, "commit", audit_params, "not_found")
    if row["customer_id"] != ctx.customer_id or row["conversation_id"] != ctx.conversation_id:
        return fail(conn, ctx, tool, "commit", audit_params, "not_owner")

    if row["status"] == "committed":
        return ToolResponse(ok=True, data=json.loads(row["result_json"] or "{}"))

    if row["status"] == "pending" and datetime.now(UTC) > datetime.fromisoformat(row["expires_at"]):
        conn.execute("UPDATE confirmations SET status = 'expired' WHERE id = ?", (confirmation_id,))
        return fail(conn, ctx, tool, "commit", audit_params, "confirmation_expired")
    if row["status"] != "pending":
        return fail(conn, ctx, tool, "commit", audit_params, "confirmation_expired")

    params: dict[str, Any] = json.loads(row["params_json"])
    response = apply(params)
    if not response.ok:
        code = (response.error or {}).get("code", "error")
        return fail(conn, ctx, tool, "commit", params, code)

    conn.execute(
        "UPDATE confirmations SET status = 'committed', result_json = ? WHERE id = ?",
        (json.dumps(response.data), confirmation_id),
    )
    audit(conn, ctx, tool, "commit", params, "ok")
    return response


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
    if status == "pending" and datetime.now(UTC) > datetime.fromisoformat(row["expires_at"]):
        conn.execute("UPDATE confirmations SET status = 'expired' WHERE id = ?", (confirmation_id,))
        status = "expired"

    payload: dict[str, Any] = {
        "confirmation_id": confirmation_id,
        "status": status,
        "tool": row["tool_name"],
    }
    if row["result_json"]:
        payload["result"] = json.loads(row["result_json"])
    return ToolResponse(ok=True, data=payload)
