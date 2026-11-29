"""SQLite: schemat, połączenie i inicjalizacja (docs/actions.md)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from mock_bank.config import Settings
from mock_bank.seed import load_seed

_SCHEMA = """
CREATE TABLE IF NOT EXISTS customers (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    persona_key TEXT NOT NULL UNIQUE,
    email_masked TEXT NOT NULL,
    phone_masked TEXT NOT NULL,
    is_default INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS cards (
    card_ref TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL REFERENCES customers(id),
    card_type TEXT NOT NULL CHECK (card_type IN ('debit', 'credit')),
    last4 TEXT NOT NULL,
    status TEXT NOT NULL CHECK (
        status IN ('active', 'temp_blocked', 'blocked', 'inactive')
    )
);

CREATE TABLE IF NOT EXISTS access (
    customer_id TEXT PRIMARY KEY REFERENCES customers(id),
    status TEXT NOT NULL CHECK (status IN ('active', 'locked')),
    failed_attempts INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS confirmations (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL,
    customer_id TEXT NOT NULL REFERENCES customers(id),
    tool_name TEXT NOT NULL,
    params_json TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('pending', 'committed', 'expired')),
    result_json TEXT
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    conversation_id TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    tool TEXT NOT NULL,
    phase TEXT NOT NULL CHECK (phase IN ('read', 'prepare', 'commit')),
    params_json TEXT NOT NULL,
    outcome TEXT NOT NULL
);
"""


def init_database(settings: Settings) -> None:
    path = Path(settings.database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as conn:
        conn.executescript(_SCHEMA)
        count = conn.execute("SELECT COUNT(*) FROM customers").fetchone()
        if count is not None and count[0] == 0:
            load_seed(conn)
        conn.commit()


@contextmanager
def connection(settings: Settings) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(settings.database_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()
