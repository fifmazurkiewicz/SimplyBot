"""Narzędzie złożone protective_lock (A-26, A-27): atomowo blokady ochronne + zgłoszenie.

- `fraud_report`: wszystkie aktywne karty → `temp_blocked` oraz blokada dostępu.
- `suspicious_transaction`: zgłoszenie transakcji (+ opcjonalnie blokada czasowa karty).
Całość w jednej transakcji SQLite: błąd w trakcie = brak jakiejkolwiek zmiany.
"""

from __future__ import annotations

import secrets
import sqlite3
from datetime import UTC, datetime, timedelta
from typing import Any

from mock_bank.config import Settings
from mock_bank.models import ToolResponse
from mock_bank.tools.access import access_status
from mock_bank.tools.confirm import Ctx, commit_confirmation, create_confirmation, fail

TOOL = "protective_lock"
DISPUTE_RESPONSE_DAYS = 14


def prepare_protective_lock(
    conn: sqlite3.Connection,
    settings: Settings,
    ctx: Ctx,
    *,
    reason: str,
    transaction_ref: str | None,
    card_ref: str | None,
) -> ToolResponse:
    audit_params = {"reason": reason, "transaction_ref": transaction_ref, "card_ref": card_ref}
    cards: list[sqlite3.Row] = []
    effect: dict[str, Any] = {"action": TOOL, "reason": reason}
    params: dict[str, Any] = {"reason": reason}

    if reason == "fraud_report":
        cards = conn.execute(
            "SELECT card_ref, card_type, last4 FROM cards "
            "WHERE customer_id = ? AND status = 'active' "
            "ORDER BY CASE card_type WHEN 'debit' THEN 0 ELSE 1 END, card_ref",
            (ctx.customer_id,),
        ).fetchall()
        lock_access = access_status(conn, ctx.customer_id)[0] != "locked"
        if not cards and not lock_access:
            return fail(conn, ctx, TOOL, "prepare", audit_params, "invalid_state")
        params.update(lock_access=lock_access)
        effect.update(lock_access=lock_access)
    else:
        if transaction_ref is None:
            return fail(conn, ctx, TOOL, "prepare", audit_params, "invalid_request")
        tx = conn.execute(
            "SELECT t.*, a.customer_id FROM transactions t "
            "JOIN accounts a ON a.account_ref = t.account_ref WHERE t.transaction_ref = ?",
            (transaction_ref,),
        ).fetchone()
        if tx is None:
            return fail(conn, ctx, TOOL, "prepare", audit_params, "not_found")
        if tx["customer_id"] != ctx.customer_id:
            return fail(conn, ctx, TOOL, "prepare", audit_params, "not_owner")
        if conn.execute(
            "SELECT 1 FROM disputes WHERE transaction_ref = ?", (transaction_ref,)
        ).fetchone():
            return fail(conn, ctx, TOOL, "prepare", audit_params, "invalid_state")
        if card_ref is not None:
            card = conn.execute(
                "SELECT card_ref, customer_id, card_type, last4, status FROM cards "
                "WHERE card_ref = ?",
                (card_ref,),
            ).fetchone()
            if card is None:
                return fail(conn, ctx, TOOL, "prepare", audit_params, "not_found")
            if card["customer_id"] != ctx.customer_id:
                return fail(conn, ctx, TOOL, "prepare", audit_params, "not_owner")
            if card["status"] != "active":
                return fail(conn, ctx, TOOL, "prepare", audit_params, "invalid_state")
            cards = [card]
        params.update(transaction_ref=transaction_ref)
        effect.update(
            transaction={
                "booked_on": tx["booked_on"],
                "amount_minor": tx["amount_minor"],
                "currency": tx["currency"],
                "counterparty": tx["counterparty"],
            },
            lock_access=False,
        )

    params["card_refs"] = [c["card_ref"] for c in cards]
    effect["cards"] = [{"card_type": c["card_type"], "last4": c["last4"]} for c in cards]
    return create_confirmation(conn, settings, ctx, TOOL, params, effect)


def commit_protective_lock(
    conn: sqlite3.Connection, ctx: Ctx, confirmation_id: str
) -> ToolResponse:
    def apply(params: dict[str, Any]) -> ToolResponse:
        # Najpierw sprawdzenia, potem zmiany: odmowa nie zostawia częściowego stanu.
        for ref in params["card_refs"]:
            card = conn.execute(
                "SELECT status FROM cards WHERE card_ref = ? AND customer_id = ?",
                (ref, ctx.customer_id),
            ).fetchone()
            if card is None:
                return ToolResponse(ok=False, error={"code": "not_found"})
            if card["status"] != "active":
                return ToolResponse(ok=False, error={"code": "invalid_state"})
        tx_ref = params.get("transaction_ref")
        if (
            tx_ref
            and conn.execute(
                "SELECT 1 FROM disputes WHERE transaction_ref = ?", (tx_ref,)
            ).fetchone()
        ):
            return ToolResponse(ok=False, error={"code": "invalid_state"})

        result: dict[str, Any] = {"reason": params["reason"]}
        for ref in params["card_refs"]:
            conn.execute(
                "UPDATE cards SET status = 'temp_blocked' WHERE card_ref = ? AND customer_id = ?",
                (ref, ctx.customer_id),
            )
        result["cards_blocked"] = [
            {"card_ref": ref, "status": "temp_blocked"} for ref in params["card_refs"]
        ]

        if params.get("lock_access"):
            conn.execute(
                "INSERT INTO access (customer_id, status, failed_attempts) VALUES (?, 'locked', 0) "
                "ON CONFLICT(customer_id) DO UPDATE SET status = 'locked'",
                (ctx.customer_id,),
            )
        result["access"] = "locked" if params.get("lock_access") else "unchanged"

        if tx_ref:
            dispute_ref = f"d_{secrets.token_hex(4)}"
            due = (datetime.now(UTC) + timedelta(days=DISPUTE_RESPONSE_DAYS)).date().isoformat()
            conn.execute(
                "INSERT INTO disputes (dispute_ref, customer_id, transaction_ref, reason, status, "
                "response_due) VALUES (?, ?, ?, 'suspicious_transaction', 'open', ?)",
                (dispute_ref, ctx.customer_id, tx_ref, due),
            )
            result.update(dispute_ref=dispute_ref, response_due=due)
        return ToolResponse(ok=True, data=result)

    return commit_confirmation(conn, ctx, TOOL, confirmation_id, apply)
