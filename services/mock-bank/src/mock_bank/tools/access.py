"""Dostęp do bankowości (A-18, A-19): get_access_status, unlock_access, send_password_reset."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from typing import Any

from mock_bank.config import Settings
from mock_bank.models import ToolResponse
from mock_bank.tools.confirm import Ctx, audit, commit_confirmation, create_confirmation, fail


def access_status(conn: sqlite3.Connection, customer_id: str) -> tuple[str, int]:
    """Brak wiersza `access` = dostęp aktywny."""
    row = conn.execute(
        "SELECT status, failed_attempts FROM access WHERE customer_id = ?", (customer_id,)
    ).fetchone()
    return (row["status"], row["failed_attempts"]) if row else ("active", 0)


def get_access_status(conn: sqlite3.Connection, ctx: Ctx) -> ToolResponse:
    status, attempts = access_status(conn, ctx.customer_id)
    audit(conn, ctx, "get_access_status", "read", {}, "ok")
    return ToolResponse(ok=True, data={"status": status, "failed_attempts": attempts})


def prepare_unlock_access(conn: sqlite3.Connection, settings: Settings, ctx: Ctx) -> ToolResponse:
    status, _ = access_status(conn, ctx.customer_id)
    if status != "locked":
        return fail(conn, ctx, "unlock_access", "prepare", {}, "invalid_state")
    return create_confirmation(
        conn, settings, ctx, "unlock_access", {}, {"action": "unlock_access"}
    )


def commit_unlock_access(conn: sqlite3.Connection, ctx: Ctx, confirmation_id: str) -> ToolResponse:
    def apply(_: dict[str, Any]) -> ToolResponse:
        status, _attempts = access_status(conn, ctx.customer_id)
        if status != "locked":
            return ToolResponse(ok=False, error={"code": "invalid_state"})
        conn.execute(
            "UPDATE access SET status = 'active', failed_attempts = 0 WHERE customer_id = ?",
            (ctx.customer_id,),
        )
        return ToolResponse(ok=True, data={"status": "active"})

    return commit_confirmation(conn, ctx, "unlock_access", confirmation_id, apply)


def _contact(conn: sqlite3.Connection, customer_id: str, channel: str) -> str | None:
    query = (
        "SELECT email_masked FROM customers WHERE id = ?"
        if channel == "email"
        else "SELECT phone_masked FROM customers WHERE id = ?"
    )
    row = conn.execute(query, (customer_id,)).fetchone()
    return None if row is None else str(row[0])


def prepare_send_password_reset(
    conn: sqlite3.Connection, settings: Settings, ctx: Ctx, *, channel: str
) -> ToolResponse:
    params = {"channel": channel}
    contact = _contact(conn, ctx.customer_id, channel)
    if contact is None:
        return fail(conn, ctx, "send_password_reset", "prepare", params, "not_found")
    effect = {"action": "send_password_reset", "channel": channel, "contact_masked": contact}
    return create_confirmation(conn, settings, ctx, "send_password_reset", params, effect)


def commit_send_password_reset(
    conn: sqlite3.Connection, ctx: Ctx, confirmation_id: str
) -> ToolResponse:
    def apply(params: dict[str, Any]) -> ToolResponse:
        contact = _contact(conn, ctx.customer_id, params["channel"])
        if contact is None:
            return ToolResponse(ok=False, error={"code": "not_found"})
        conn.execute(
            "INSERT INTO password_resets (customer_id, channel, created_at) VALUES (?, ?, ?)",
            (ctx.customer_id, params["channel"], datetime.now(UTC).isoformat()),
        )
        # Link nigdy nie wychodzi z mock-banku (D-05): wynik niesie tylko zamaskowany kontakt.
        return ToolResponse(
            ok=True,
            data={"channel": params["channel"], "contact_masked": contact, "sent": True},
        )

    return commit_confirmation(conn, ctx, "send_password_reset", confirmation_id, apply)
