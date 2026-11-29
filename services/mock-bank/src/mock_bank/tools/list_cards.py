"""Narzędzie list_cards — odczyt kart persony."""

from __future__ import annotations

import sqlite3

from mock_bank.audit import append_audit
from mock_bank.models import ListCardsData, ToolResponse


def list_cards(
    conn: sqlite3.Connection,
    *,
    conversation_id: str,
    customer_id: str,
) -> ToolResponse:
    customer = conn.execute("SELECT id FROM customers WHERE id = ?", (customer_id,)).fetchone()
    if customer is None:
        append_audit(
            conn,
            conversation_id=conversation_id,
            customer_id=customer_id,
            tool="list_cards",
            phase="read",
            params={},
            outcome="not_found",
        )
        return ToolResponse(ok=False, error={"code": "not_found"})

    rows = conn.execute(
        """
        SELECT card_ref, card_type, last4, status
        FROM cards
        WHERE customer_id = ?
        ORDER BY CASE card_type WHEN 'debit' THEN 0 WHEN 'credit' THEN 1 ELSE 2 END, card_ref
        """,
        (customer_id,),
    ).fetchall()

    cards = [
        {
            "card_ref": row["card_ref"],
            "card_type": row["card_type"],
            "last4": row["last4"],
            "status": row["status"],
        }
        for row in rows
    ]
    data = ListCardsData.model_validate({"cards": cards})
    append_audit(
        conn,
        conversation_id=conversation_id,
        customer_id=customer_id,
        tool="list_cards",
        phase="read",
        params={"count": len(cards)},
        outcome="ok",
    )
    return ToolResponse(ok=True, data=data.model_dump())
