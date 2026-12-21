"""Schemat SQLite kont SimplyBota (osobne od Raggera, D-61)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    id TEXT PRIMARY KEY,
    login TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('admin', 'user')),
    must_change_password INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    last_login_at TEXT
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    csrf_token TEXT NOT NULL,
    created_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    absolute_expires_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS login_attempts (
    key TEXT PRIMARY KEY,
    failures INTEGER NOT NULL DEFAULT 0,
    locked_until TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS account_voice_settings (
    account_id TEXT PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE,
    profile_id TEXT,
    elevenlabs_voice_id TEXT,
    speech_rate REAL,
    updated_at TEXT NOT NULL
);

-- D-125: rejestr grup dokumentów (źródło prawdy o treści: Ragger) i członkostwo kont.
CREATE TABLE IF NOT EXISTS doc_groups (
    group_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS doc_group_members (
    group_id TEXT NOT NULL REFERENCES doc_groups(group_id) ON DELETE CASCADE,
    account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('owner', 'member')),
    added_at TEXT NOT NULL,
    PRIMARY KEY (group_id, account_id)
);

CREATE TABLE IF NOT EXISTS account_doc_group_default (
    account_id TEXT PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE,
    group_id TEXT NOT NULL
);
"""


def init_database(path: str) -> None:
    db_path = Path(path)
    if path != ":memory:":
        db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as conn:
        conn.executescript(_SCHEMA)
        # Migracja w miejscu: tryb rozmowy głosowej (chained_elevenlabs | gemini_live).
        columns = {row[1] for row in conn.execute("PRAGMA table_info(account_voice_settings)")}
        if "voice_mode" not in columns:
            conn.execute("ALTER TABLE account_voice_settings ADD COLUMN voice_mode TEXT")
        if "live_settings" not in columns:
            # D-127: ustawienia Gemini Live per konto (JSON z białej listy).
            conn.execute("ALTER TABLE account_voice_settings ADD COLUMN live_settings TEXT")
        conn.commit()


@contextmanager
def connection(path: str) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
