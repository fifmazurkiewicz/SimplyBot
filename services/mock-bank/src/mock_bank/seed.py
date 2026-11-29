"""Wczytanie stałego seedu person (D-66) z YAML."""

from __future__ import annotations

import sqlite3
from importlib import resources
from typing import Any

import yaml  # type: ignore[import-untyped]


def load_seed(conn: sqlite3.Connection) -> None:
    raw = resources.files("mock_bank.data").joinpath("seed.yaml").read_text(encoding="utf-8")
    data: dict[str, Any] = yaml.safe_load(raw)

    for customer in data["customers"]:
        conn.execute(
            """
            INSERT OR IGNORE INTO customers (
                id, name, persona_key, email_masked, phone_masked, is_default
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                customer["id"],
                customer["name"],
                customer["persona_key"],
                customer["email_masked"],
                customer["phone_masked"],
                1 if customer.get("default") else 0,
            ),
        )

    for card in data["cards"]:
        conn.execute(
            """
            INSERT OR IGNORE INTO cards (card_ref, customer_id, card_type, last4, status)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                card["card_ref"],
                card["customer_id"],
                card["card_type"],
                card["last4"],
                card["status"],
            ),
        )

    for access in data.get("access", []):
        conn.execute(
            """
            INSERT OR IGNORE INTO access (customer_id, status, failed_attempts)
            VALUES (?, ?, ?)
            """,
            (access["customer_id"], access["status"], access["failed_attempts"]),
        )

    for account in data.get("accounts", []):
        conn.execute(
            """
            INSERT OR IGNORE INTO accounts (
                account_ref, customer_id, account_type, iban_last4, currency,
                balance_available_minor, balance_booked_minor
            )
            VALUES (:account_ref, :customer_id, :account_type, :iban_last4, :currency,
                    :balance_available_minor, :balance_booked_minor)
            """,
            account,
        )

    for tx in data.get("transactions", []):
        conn.execute(
            """
            INSERT OR IGNORE INTO transactions (
                transaction_ref, account_ref, card_ref, booked_on, amount_minor,
                currency, counterparty, title, status
            )
            VALUES (:transaction_ref, :account_ref, :card_ref, :booked_on, :amount_minor,
                    :currency, :counterparty, :title, :status)
            """,
            {"card_ref": None, **tx},
        )
