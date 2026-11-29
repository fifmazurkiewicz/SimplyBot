"""Odczyty kont i transakcji (A-10, A-11, A-27): list_accounts, get_balance, list_transactions,
find_transactions. Kwoty w groszach (`amount_minor`), formatuje bot-core."""

from __future__ import annotations

import sqlite3
from typing import Any

from mock_bank.models import ToolResponse
from mock_bank.tools.confirm import Ctx, audit, fail

_TX_COLUMNS = (
    "t.transaction_ref, t.account_ref, t.card_ref, t.booked_on, t.amount_minor, "
    "t.currency, t.counterparty, t.title, t.status"
)


def _owned_account(
    conn: sqlite3.Connection, ctx: Ctx, tool: str, account_ref: str, params: dict[str, Any]
) -> sqlite3.Row | ToolResponse:
    row: sqlite3.Row | None = conn.execute(
        "SELECT * FROM accounts WHERE account_ref = ?", (account_ref,)
    ).fetchone()
    if row is None:
        return fail(conn, ctx, tool, "read", params, "not_found")
    if row["customer_id"] != ctx.customer_id:
        return fail(conn, ctx, tool, "read", params, "not_owner")
    return row


def _tx_view(row: sqlite3.Row) -> dict[str, Any]:
    return dict(row)


def list_accounts(conn: sqlite3.Connection, ctx: Ctx) -> ToolResponse:
    rows = conn.execute(
        "SELECT account_ref, account_type, iban_last4, currency FROM accounts "
        "WHERE customer_id = ? ORDER BY account_ref",
        (ctx.customer_id,),
    ).fetchall()
    accounts = [
        {
            "account_ref": r["account_ref"],
            "account_type": r["account_type"],
            "iban_last4": r["iban_last4"],
            "currency": r["currency"],
        }
        for r in rows
    ]
    audit(conn, ctx, "list_accounts", "read", {"count": len(accounts)}, "ok")
    return ToolResponse(ok=True, data={"accounts": accounts})


def get_balance(conn: sqlite3.Connection, ctx: Ctx, *, account_ref: str) -> ToolResponse:
    params = {"account_ref": account_ref}
    account = _owned_account(conn, ctx, "get_balance", account_ref, params)
    if isinstance(account, ToolResponse):
        return account
    audit(conn, ctx, "get_balance", "read", params, "ok")
    return ToolResponse(
        ok=True,
        data={
            "account_ref": account_ref,
            "currency": account["currency"],
            "available_minor": account["balance_available_minor"],
            "booked_minor": account["balance_booked_minor"],
        },
    )


def list_transactions(
    conn: sqlite3.Connection, ctx: Ctx, *, account_ref: str, limit: int
) -> ToolResponse:
    params = {"account_ref": account_ref, "limit": limit}
    account = _owned_account(conn, ctx, "list_transactions", account_ref, params)
    if isinstance(account, ToolResponse):
        return account
    sql = (
        f"SELECT {_TX_COLUMNS} FROM transactions t WHERE t.account_ref = ? "  # noqa: S608
        "ORDER BY t.booked_on DESC, t.transaction_ref DESC LIMIT ?"
    )
    rows = conn.execute(sql, (account_ref, limit)).fetchall()
    audit(conn, ctx, "list_transactions", "read", params, "ok")
    return ToolResponse(ok=True, data={"transactions": [_tx_view(r) for r in rows]})


def find_transactions(
    conn: sqlite3.Connection,
    ctx: Ctx,
    *,
    account_ref: str | None,
    amount_minor: int | None,
    counterparty: str | None,
    limit: int,
) -> ToolResponse:
    params: dict[str, Any] = {
        "account_ref": account_ref,
        "amount_minor": amount_minor,
        "counterparty_supplied": bool(counterparty),
        "limit": limit,
    }
    if account_ref is not None:
        account = _owned_account(conn, ctx, "find_transactions", account_ref, params)
        if isinstance(account, ToolResponse):
            return account

    where = ["a.customer_id = ?"]
    args: list[Any] = [ctx.customer_id]
    if account_ref is not None:
        where.append("t.account_ref = ?")
        args.append(account_ref)
    if amount_minor is not None:
        where.append("ABS(t.amount_minor) = ?")
        args.append(amount_minor)
    if counterparty:
        escaped = counterparty.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        where.append("t.counterparty LIKE ? ESCAPE '\\' COLLATE NOCASE")
        args.append(f"%{escaped}%")
    # `where` składa się wyłącznie ze stałych fragmentów z `?`; wartości idą parametrami.
    sql = (
        f"SELECT {_TX_COLUMNS} FROM transactions t "  # noqa: S608
        "JOIN accounts a ON a.account_ref = t.account_ref "
        f"WHERE {' AND '.join(where)} ORDER BY t.booked_on DESC, t.transaction_ref DESC LIMIT ?"
    )
    rows = conn.execute(sql, (*args, limit)).fetchall()
    audit(conn, ctx, "find_transactions", "read", params, "ok")
    return ToolResponse(ok=True, data={"transactions": [_tx_view(r) for r in rows]})
