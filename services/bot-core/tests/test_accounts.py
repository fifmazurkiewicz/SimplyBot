"""CORE-14: konta, sesje, izolacja rozmów, rate limit, brak haseł w logach."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest
from bot_core.accounts.deps import CSRF_HEADER
from bot_core.accounts.passwords import hash_password
from bot_core.main import create_app
from fastapi.testclient import TestClient

from .auth_helpers import (
    ADMIN_LOGIN,
    ADMIN_PASSWORD,
    USER_LOGIN,
    USER_PASSWORD,
    authed_client,
    login,
    seed_accounts,
    settings,
)


def test_user_cannot_read_or_append_foreign_conversation(tmp_path: Path) -> None:
    """IDOR: cudza rozmowa → 404 (jak nieistniejąca)."""
    app = create_app(settings(tmp_path))
    seed_accounts(app)
    admin = TestClient(app)
    login(admin, ADMIN_LOGIN, ADMIN_PASSWORD)
    created = admin.post("/v1/conversations", json={"channel": "text"})
    assert created.status_code == 201
    cid = created.json()["conversation_id"]

    # Both sessions share the conversation store, so a 404 proves ownership
    # enforcement rather than absence from a separate application's memory.
    user = TestClient(app)
    login(user, USER_LOGIN, USER_PASSWORD)
    assert app.state.store.get(cid) is not None
    turn = user.post(f"/v1/conversations/{cid}/turns", json={"text": "Halo?"})
    assert turn.status_code == 404
    assert turn.json()["detail"] == "conversation not found"


def test_user_cannot_list_escalations(tmp_path: Path) -> None:
    user = authed_client(tmp_path, role="user")
    assert user.get("/v1/escalations").status_code == 403


def test_admin_can_list_escalations(tmp_path: Path) -> None:
    admin = authed_client(tmp_path, role="admin")
    assert admin.get("/v1/escalations").status_code == 200


def test_login_lockout_after_max_failures(tmp_path: Path) -> None:
    app = create_app(settings(tmp_path, login_max_attempts=3, login_lockout_min=15))
    seed_accounts(app)
    client = TestClient(app)

    for _ in range(3):
        bad = client.post(
            "/v1/auth/login", json={"login": ADMIN_LOGIN, "password": "wrong-password-xx"}
        )
        assert bad.status_code == 401

    locked = client.post("/v1/auth/login", json={"login": ADMIN_LOGIN, "password": ADMIN_PASSWORD})
    assert locked.status_code == 429
    assert locked.headers.get("Retry-After")
    assert locked.json()["detail"]["error"]["code"] == "login_locked"


def test_password_never_appears_in_logs(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    app = create_app(settings(tmp_path))
    seed_accounts(app)
    client = TestClient(app)
    probe = "unique-probe-pw-99"
    with caplog.at_level(logging.DEBUG):
        client.post("/v1/auth/login", json={"login": "nobody", "password": probe})
        login(client, ADMIN_LOGIN, ADMIN_PASSWORD)
        client.post(
            "/v1/auth/password",
            json={"current_password": ADMIN_PASSWORD, "new_password": "new-admin-pass12"},
        )
    blob = " ".join(r.getMessage() for r in caplog.records) + " ".join(
        str(getattr(r, "__dict__", {})) for r in caplog.records
    )
    assert probe not in blob
    assert ADMIN_PASSWORD not in blob
    assert "new-admin-pass12" not in blob


def test_mutation_without_csrf_is_rejected(tmp_path: Path) -> None:
    app = create_app(settings(tmp_path))
    seed_accounts(app)
    client = TestClient(app)
    login(client, ADMIN_LOGIN, ADMIN_PASSWORD)
    client.headers.pop(CSRF_HEADER, None)
    response = client.post("/v1/conversations", json={"channel": "text"})
    assert response.status_code == 403


def test_admin_creates_user_and_user_can_login(tmp_path: Path) -> None:
    admin = authed_client(tmp_path, role="admin")
    created = admin.post(
        "/v1/accounts",
        json={
            "login": "ola",
            "password": "ola-password-12",
            "role": "user",
            "must_change_password": True,
        },
    )
    assert created.status_code == 201
    assert created.json()["role"] == "user"

    from typing import cast

    from fastapi import FastAPI

    client = TestClient(cast(FastAPI, admin.app))
    me = login(client, "ola", "ola-password-12")
    assert me["login"] == "ola"
    assert me["must_change_password"] is True


def test_admin_lists_accounts(tmp_path: Path) -> None:
    admin = authed_client(tmp_path, role="admin")
    listed = admin.get("/v1/accounts")
    assert listed.status_code == 200
    logins = {row["login"] for row in listed.json()["accounts"]}
    assert ADMIN_LOGIN in logins
    assert USER_LOGIN in logins


def test_user_cannot_list_accounts(tmp_path: Path) -> None:
    user = authed_client(tmp_path, role="user")
    assert user.get("/v1/accounts").status_code == 403


def test_change_own_password(tmp_path: Path) -> None:
    client = authed_client(tmp_path, role="user")
    response = client.post(
        "/v1/auth/password",
        json={"current_password": USER_PASSWORD, "new_password": "fresh-user-pass1"},
    )
    assert response.status_code == 200
    me = client.get("/v1/me")
    assert me.status_code == 200


def test_production_starts_with_bootstrap_hash(tmp_path: Path) -> None:
    password_hash = hash_password("bootstrap-admin1")
    app = create_app(
        settings(
            tmp_path,
            environment="production",
            bootstrap_admin_login="boot",
            bootstrap_admin_password_hash=password_hash,
            session_cookie_secure=True,
        )
    )
    assert app.state.accounts.count() == 1
    client = TestClient(app)
    me = login(client, "boot", "bootstrap-admin1")
    assert me["role"] == "admin"
    assert me["must_change_password"] is True


def test_admin_env_bootstraps_first_admin(tmp_path: Path) -> None:
    app = create_app(
        settings(
            tmp_path,
            environment="production",
            admin_login="env-admin",
            admin_password="env-admin-pass1",
            session_cookie_secure=True,
        )
    )
    assert app.state.accounts.count() == 1
    client = TestClient(app)
    me = login(client, "env-admin", "env-admin-pass1")
    assert me["role"] == "admin"
    assert me["must_change_password"] is False


def test_admin_env_allows_short_password_bootstrap(tmp_path: Path) -> None:
    """ADMIN_LOGIN/ADMIN_PASSWORD z .env (np. admin/admin) omijają politykę ≥12 przy bootstrapie."""
    app = create_app(
        settings(
            tmp_path,
            admin_login="admin",
            admin_password="admin",
        )
    )
    assert app.state.accounts.get_by_login("admin") is not None
    client = TestClient(app)
    response = client.post("/v1/auth/login", json={"login": "admin", "password": "admin"})
    assert response.status_code == 200


def test_production_admin_env_still_enforces_password_policy(tmp_path: Path) -> None:
    """W production skip nie działa — krótkie ADMIN_PASSWORD nie bootstrapuje konta."""
    from bot_core.accounts.store import AccountStore

    with pytest.raises(ValueError, match="co najmniej 12 znaków") as failure:
        create_app(
            settings(
                tmp_path,
                environment="production",
                admin_login="admin",
                admin_password="admin",
                session_cookie_secure=True,
            )
        )
    assert "admin" not in str(failure.value)  # komunikat nie ujawnia hasła ani loginu
    assert AccountStore(str(tmp_path / "accounts.sqlite")).count() == 0


def test_create_account_api_rejects_short_password(tmp_path: Path) -> None:
    """POST /v1/accounts zawsze egzekwuje ≥12 — skip tylko dla lokalnego bootstrapu."""
    admin = authed_client(tmp_path, role="admin")
    response = admin.post(
        "/v1/accounts",
        json={"login": "shortie", "password": "admin", "role": "user"},
    )
    assert response.status_code == 422
    assert response.json()["detail"]["error"]["code"] == "weak_password"
    logins = {row["login"] for row in admin.get("/v1/accounts").json()["accounts"]}
    assert "shortie" not in logins
