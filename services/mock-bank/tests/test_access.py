"""Dostęp do bankowości (A-18, A-19): get_access_status, unlock_access, send_password_reset."""

from typing import Any

from fastapi.testclient import TestClient
from mock_bank.config import Settings

TOMASZ = {"X-Persona-Id": "pers_tomasz"}  # seed: dostęp zablokowany po 3 próbach


def _call(client: TestClient, headers: dict[str, str], path: str, body: dict[str, Any]) -> Any:
    return client.post(f"/v1/tools/{path}", json=body, headers=headers).json()


def test_get_access_status_reports_locked_and_active(
    client: TestClient, headers: dict[str, str]
) -> None:
    assert _call(client, {**headers, **TOMASZ}, "get_access_status", {})["data"] == {
        "status": "locked",
        "failed_attempts": 3,
    }
    assert _call(client, headers, "get_access_status", {})["data"]["status"] == "active"


def test_unlock_access_prepare_commit_unlocks(client: TestClient, headers: dict[str, str]) -> None:
    h = {**headers, **TOMASZ}
    prep = _call(client, h, "unlock_access/prepare", {})
    assert prep["data"]["effect"] == {"action": "unlock_access"}

    done = _call(
        client, h, "unlock_access/commit", {"confirmation_id": prep["data"]["confirmation_id"]}
    )

    assert done == {"ok": True, "data": {"status": "active"}}
    assert _call(client, h, "get_access_status", {})["data"] == {
        "status": "active",
        "failed_attempts": 0,
    }


def test_unlock_access_invalid_state_when_not_locked(
    client: TestClient, headers: dict[str, str]
) -> None:
    assert _call(client, headers, "unlock_access/prepare", {}) == {
        "ok": False,
        "error": {"code": "invalid_state"},
    }


def test_unlock_access_commit_is_idempotent(client: TestClient, headers: dict[str, str]) -> None:
    h = {**headers, **TOMASZ}
    cid = _call(client, h, "unlock_access/prepare", {})["data"]["confirmation_id"]

    first = _call(client, h, "unlock_access/commit", {"confirmation_id": cid})
    second = _call(client, h, "unlock_access/commit", {"confirmation_id": cid})

    assert first == second
    assert first["ok"] is True


def test_unlock_access_confirmation_of_other_persona_is_not_owner(
    client: TestClient, headers: dict[str, str]
) -> None:
    cid = _call(client, {**headers, **TOMASZ}, "unlock_access/prepare", {})["data"][
        "confirmation_id"
    ]

    stolen = _call(client, headers, "unlock_access/commit", {"confirmation_id": cid})

    assert stolen == {"ok": False, "error": {"code": "not_owner"}}
    assert (
        _call(client, {**headers, **TOMASZ}, "get_access_status", {})["data"]["status"] == "locked"
    )


def test_unlock_access_commit_expired(
    short_ttl_client: TestClient, headers: dict[str, str]
) -> None:
    import time

    h = {**headers, **TOMASZ}
    cid = _call(short_ttl_client, h, "unlock_access/prepare", {})["data"]["confirmation_id"]
    time.sleep(0.05)

    done = _call(short_ttl_client, h, "unlock_access/commit", {"confirmation_id": cid})

    assert done == {"ok": False, "error": {"code": "confirmation_expired"}}
    assert _call(short_ttl_client, h, "get_access_status", {})["data"]["status"] == "locked"


def test_send_password_reset_prepare_shows_masked_contact_only(
    client: TestClient, headers: dict[str, str]
) -> None:
    prep = _call(client, headers, "send_password_reset/prepare", {"channel": "email"})

    assert prep["data"]["effect"] == {
        "action": "send_password_reset",
        "channel": "email",
        "contact_masked": "l***@example.test",
    }


def test_send_password_reset_commit_sends_without_leaking_link_or_secret(
    client: TestClient, headers: dict[str, str]
) -> None:
    cid = _call(client, headers, "send_password_reset/prepare", {"channel": "sms"})["data"][
        "confirmation_id"
    ]

    done = _call(client, headers, "send_password_reset/commit", {"confirmation_id": cid})

    assert done == {
        "ok": True,
        "data": {"channel": "sms", "contact_masked": "+48 *** *** 112", "sent": True},
    }
    audit = client.get("/v1/audit", headers=headers).text.lower()
    assert "http" not in audit and "token" not in audit


def test_send_password_reset_rejects_unknown_channel(
    client: TestClient, headers: dict[str, str]
) -> None:
    response = client.post(
        "/v1/tools/send_password_reset/prepare", json={"channel": "post"}, headers=headers
    )

    assert response.status_code == 422


def test_send_password_reset_commit_is_idempotent_and_sends_once(
    client: TestClient, headers: dict[str, str], settings: Settings
) -> None:
    import sqlite3

    cid = _call(client, headers, "send_password_reset/prepare", {"channel": "email"})["data"][
        "confirmation_id"
    ]
    first = _call(client, headers, "send_password_reset/commit", {"confirmation_id": cid})
    second = _call(client, headers, "send_password_reset/commit", {"confirmation_id": cid})

    assert first == second
    with sqlite3.connect(settings.database_path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM password_resets").fetchone()[0] == 1


def test_send_password_reset_commit_expired(
    short_ttl_client: TestClient, headers: dict[str, str]
) -> None:
    import time

    cid = _call(short_ttl_client, headers, "send_password_reset/prepare", {"channel": "email"})[
        "data"
    ]["confirmation_id"]
    time.sleep(0.05)

    done = _call(short_ttl_client, headers, "send_password_reset/commit", {"confirmation_id": cid})

    assert done == {"ok": False, "error": {"code": "confirmation_expired"}}
