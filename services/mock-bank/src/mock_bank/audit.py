"""Zapis audytu: odczyty, prepare, commit i odmowy."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from typing import Any


def append_audit(
    conn: sqlite3.Connection,
    *,
    conversation_id: str,
    customer_id: str,
    tool: str,
    phase: str,
    params: dict[str, Any],
    outcome: str,
) -> None:
    now = datetime.now(UTC).isoformat()
    conn.execute(
        """
        INSERT INTO audit_log (
            created_at, conversation_id, customer_id, tool, phase, params_json, outcome
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (now, conversation_id, customer_id, tool, phase, json.dumps(params), outcome),
    )


def list_audit(conn: sqlite3.Connection, *, customer_id: str | None = None) -> list[dict[str, Any]]:
    if customer_id:
        rows = conn.execute(
            """
            SELECT id, created_at, conversation_id, customer_id, tool, phase, params_json, outcome
            FROM audit_log
            WHERE customer_id = ?
            ORDER BY id
            """,
            (customer_id,),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT id, created_at, conversation_id, customer_id, tool, phase, params_json, outcome
            FROM audit_log
            ORDER BY id
            """
        ).fetchall()

    entries: list[dict[str, Any]] = []
    for row in rows:
        entries.append(
            {
                "id": row["id"],
                "created_at": row["created_at"],
                "conversation_id": row["conversation_id"],
                "customer_id": row["customer_id"],
                "tool": row["tool"],
                "phase": row["phase"],
                "params": json.loads(row["params_json"]),
                "outcome": row["outcome"],
            }
        )
    return entries
