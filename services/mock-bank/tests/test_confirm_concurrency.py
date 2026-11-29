"""Równoczesne zatwierdzenia nie powtarzają akcji (ADR 0001 §4, R-10)."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier
from typing import Any

from mock_bank.config import Settings
from mock_bank.db import connection, init_database
from mock_bank.models import ToolResponse
from mock_bank.tools.access import commit_send_password_reset, prepare_send_password_reset
from mock_bank.tools.confirm import Ctx


def test_concurrent_commits_send_only_one_password_reset(settings: Settings) -> None:
    init_database(settings)
    ctx = Ctx("conv-concurrent-reset", "pers_lena")
    with connection(settings) as conn:
        prepared = prepare_send_password_reset(conn, settings, ctx, channel="email")
    assert prepared.data is not None
    confirmation_id = prepared.data["confirmation_id"]
    pending_reads = Barrier(2)

    class ConcurrentConnection(sqlite3.Connection):
        def execute(self, sql: str, parameters: Any = (), /) -> sqlite3.Cursor:
            cursor = super().execute(sql, parameters)
            # Force both unprotected readers to see pending. A write transaction
            # acquired before reading serializes them and needs no rendezvous.
            if sql.startswith("SELECT") and "confirmations" in sql and not self.in_transaction:
                pending_reads.wait(timeout=5)
            return cursor

    def commit() -> ToolResponse:
        with closing(sqlite3.connect(settings.database_path, factory=ConcurrentConnection)) as conn:
            conn.row_factory = sqlite3.Row
            with conn:
                return commit_send_password_reset(conn, ctx, confirmation_id)

    with ThreadPoolExecutor(max_workers=2) as executor:
        commits = [executor.submit(commit) for _ in range(2)]
        results = [future.result(timeout=10) for future in commits]

    assert results[0].ok is True
    assert results[0] == results[1]
    with connection(settings) as conn:
        resets = conn.execute("SELECT customer_id, channel FROM password_resets").fetchall()
    assert [tuple(row) for row in resets] == [("pers_lena", "email")]
