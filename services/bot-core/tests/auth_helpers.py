"""Wspólne logowanie do TestClient (CORE-14). Hasła tylko w testach (ruff S106)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from bot_core.accounts.deps import CSRF_HEADER
from bot_core.config import Settings
from bot_core.main import create_app
from fastapi.testclient import TestClient

ADMIN_LOGIN = "admin"
ADMIN_PASSWORD = "test-admin-pass-1"
USER_LOGIN = "tester"
USER_PASSWORD = "test-user-pass-12"

FAST = {
    "filler_after_s": 0.05,
    "timeout_knowledge_s": 0.2,
    "timeout_first_sentence_s": 1.0,
    "chat_timeout_knowledge_s": 0.2,
    "chat_timeout_turn_s": 1.0,
}


def settings(tmp_path: Path, **overrides: Any) -> Settings:
    base: dict[str, Any] = {
        "environment": "test",
        "knowledge_client": "fake",
        "classifier_backend": "stub",
        "accounts_db_path": str(tmp_path / "accounts.sqlite"),
        "conversations_db_path": str(tmp_path / "conversations.sqlite"),
        "login_max_attempts": 5,
        "login_lockout_min": 15,
        # Nie dziedzicz ADMIN_* z shell/.env — seed_accounts ustawia własne hasła testowe.
        "admin_login": "",
        "admin_password": "",
        **FAST,
        **overrides,
    }
    return Settings(_env_file=None, **base)


def seed_accounts(app: Any) -> None:
    store = app.state.accounts
    if store.get_by_login(ADMIN_LOGIN) is None:
        store.create_account(ADMIN_LOGIN, ADMIN_PASSWORD, "admin")
    if store.get_by_login(USER_LOGIN) is None:
        store.create_account(USER_LOGIN, USER_PASSWORD, "user")


def login(client: TestClient, login_name: str, password: str) -> dict[str, Any]:
    response = client.post("/v1/auth/login", json={"login": login_name, "password": password})
    assert response.status_code == 200, response.text
    csrf = client.cookies.get("sb_csrf")
    assert csrf
    client.headers[CSRF_HEADER] = csrf
    body: dict[str, Any] = response.json()
    return body


def authed_client(
    tmp_path: Path,
    *,
    role: str = "admin",
    app_settings: Settings | None = None,
    **create_kwargs: Any,
) -> TestClient:
    app = create_app(app_settings or settings(tmp_path), **create_kwargs)
    seed_accounts(app)
    client = TestClient(app)
    if role == "admin":
        login(client, ADMIN_LOGIN, ADMIN_PASSWORD)
    else:
        login(client, USER_LOGIN, USER_PASSWORD)
    return client
