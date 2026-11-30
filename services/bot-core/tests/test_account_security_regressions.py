"""CORE-14 security contracts: bootstrap, brute-force and credential privacy.

Sources: s2-core-14-accounts/{plan,research}.md; referenced frontend-spec §5.1/5.4.
Risk: high impact / medium likelihood for auth bypass and credential disclosure;
real API + SQLite checks, without real credentials, network or provider calls.
"""

import sqlite3
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from pathlib import Path
from threading import Barrier
from typing import Any

import pytest
from bot_core.accounts import db
from bot_core.accounts.passwords import verify_password
from bot_core.accounts.rate_limit import LoginRateLimiter
from bot_core.accounts.store import AccountStore
from bot_core.main import create_app
from fastapi.testclient import TestClient

from .auth_helpers import authed_client, login, settings


def test_forged_forwarded_ips_do_not_bypass_peer_login_limit(tmp_path: Path) -> None:
    app = create_app(settings(tmp_path, login_max_attempts=100, login_max_attempts_ip=2))
    client = TestClient(app)

    results = [
        client.post(
            "/v1/auth/login",
            json={"login": f"unknown-{attempt}", "password": "synthetic-wrong-pass"},
            headers={"X-Forwarded-For": f"192.0.2.{attempt + 1}"},
        )
        for attempt in range(3)
    ]

    assert [result.status_code for result in results] == [401, 401, 429]
    assert results[-1].headers.get("Retry-After")


def test_temporary_password_allows_only_replacement_or_logout(tmp_path: Path) -> None:
    app = create_app(settings(tmp_path))
    app.state.accounts.create_account(
        "temporary-admin", "synthetic-temp-pass", "admin", must_change_password=True
    )
    client = TestClient(app)
    me = login(client, "temporary-admin", "synthetic-temp-pass")
    assert me["must_change_password"] is True
    assert client.get("/v1/me").status_code == 200

    blocked = client.post("/v1/conversations", json={"channel": "text"})
    assert blocked.status_code == 403
    assert blocked.json()["detail"]["error"]["code"] == "password_change_required"
    assert client.get("/v1/escalations").status_code == 403
    assert (
        client.post(
            "/v1/accounts", json={"login": "new-user", "password": "synthetic-new-user"}
        ).status_code
        == 403
    )

    another_session = TestClient(app)
    login(another_session, "temporary-admin", "synthetic-temp-pass")
    assert another_session.post("/v1/auth/logout").status_code == 204
    assert another_session.get("/v1/me").status_code == 401

    replaced = client.post(
        "/v1/auth/password",
        json={
            "current_password": "synthetic-temp-pass",
            "new_password": "synthetic-replaced-pass",
        },
    )
    assert replaced.status_code == 200
    assert replaced.json()["must_change_password"] is False
    # Replacement rotates session and CSRF cookies; the browser uses the new token.
    client.headers["X-CSRF-Token"] = client.cookies["sb_csrf"]
    assert client.post("/v1/conversations", json={"channel": "text"}).status_code == 201
    assert client.get("/v1/escalations").status_code == 200
    assert (
        client.post(
            "/v1/accounts", json={"login": "new-user", "password": "synthetic-new-user"}
        ).status_code
        == 201
    )


@pytest.mark.parametrize(
    ("route", "field", "other_fields"),
    [
        ("/v1/auth/login", "password", {"login": "admin"}),
        ("/v1/auth/password", "current_password", {"new_password": "synthetic-replacement"}),
        ("/v1/auth/password", "new_password", {"current_password": "test-admin-pass-1"}),
        ("/v1/accounts", "password", {"login": "new-user"}),
    ],
)
def test_malformed_credentials_are_not_reflected_in_validation_errors(
    tmp_path: Path, route: str, field: str, other_fields: dict[str, str]
) -> None:
    client = authed_client(tmp_path)
    probe = "synthetic-validation-secret-42"

    response = client.post(route, json={**other_fields, field: {"probe": probe}})

    assert response.status_code == 422
    assert probe not in response.text


@pytest.mark.parametrize("failure_count", [2, 3])
def test_parallel_login_failures_preserve_lockout_counter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure_count: int
) -> None:
    """CORE-14 plan/§5.1: concurrent failures count toward the same brute-force limit."""
    path = str(tmp_path / "accounts.sqlite")
    db.init_database(path)
    limiter = LoginRateLimiter(path, max_attempts=2, lockout_minutes=15)
    reads = Barrier(failure_count)

    class ConcurrentConnection(sqlite3.Connection):
        def execute(self, sql: str, parameters: Any = (), /) -> sqlite3.Cursor:
            cursor = super().execute(sql, parameters)
            # Force unprotected readers to see the same count. A write lock
            # acquired before the read serializes them without this rendezvous.
            if "SELECT failures, locked_until" in sql and not self.in_transaction:
                reads.wait(timeout=5)
            return cursor

    @contextmanager
    def connection(database_path: str) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(database_path, factory=ConcurrentConnection)) as conn:
            conn.row_factory = sqlite3.Row
            with conn:
                yield conn

    with monkeypatch.context() as patch:
        patch.setattr(db, "connection", connection)
        with ThreadPoolExecutor(max_workers=failure_count) as executor:
            attempts = [
                executor.submit(limiter.register_failure, "login:target")
                for _ in range(failure_count)
            ]
            for attempt in attempts:
                attempt.result(timeout=10)

    assert limiter.check("login:target") is not None


@pytest.mark.parametrize("must_change", [False, True])
def test_password_rehash_preserves_required_change_flag(tmp_path: Path, must_change: bool) -> None:
    """Spec §5.1 rehash must preserve the independent §5.4 temporary-password policy."""
    store = AccountStore(str(tmp_path / "accounts.sqlite"))
    account = store.create_account(
        "synthetic-user", "synthetic-original-pass", "user", must_change_password=must_change
    )

    store.set_password(account.id, "synthetic-rehashed-pass", clear_must_change=False)

    refreshed = store.get_by_id(account.id)
    assert refreshed is not None
    assert refreshed.must_change_password is must_change
    assert verify_password(refreshed.password_hash, "synthetic-rehashed-pass")
    assert not verify_password(refreshed.password_hash, "synthetic-original-pass")
