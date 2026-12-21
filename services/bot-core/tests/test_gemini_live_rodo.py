"""SB-gemini-rodo: rozmowy Gemini Live podlegają tej samej retencji, eksportowi i usunięciu."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from bot_core.conversations import ConversationStore
from bot_core.routers import voice_live
from fastapi.testclient import TestClient

from .auth_helpers import ADMIN_LOGIN, ADMIN_PASSWORD, USER_LOGIN, login
from .test_voice_live import _client, _start


@pytest.fixture(autouse=True)
def _reset_throttle() -> None:
    voice_live._recent_sessions.clear()


def _live_with_speech(client: TestClient, text: str) -> str:
    cid: str = _start(client)["conversation_id"]
    assert (
        client.post(f"/v1/live/{cid}/transcript", json={"role": "user", "text": text}).status_code
        == 204
    )
    return cid


def _admin(user_client: TestClient) -> TestClient:
    admin = TestClient(user_client.app)
    login(admin, ADMIN_LOGIN, ADMIN_PASSWORD)
    return admin


def _user_id(client: TestClient) -> str:
    account = client.app.state.accounts.get_by_login(USER_LOGIN)  # type: ignore[attr-defined]
    assert account is not None
    return str(account.id)


def test_export_contains_the_live_conversation_marked_as_gemini_live_and_its_speech(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = _client(tmp_path, monkeypatch)
    cid = _live_with_speech(user, "dzień dobry, pytam o kartę")

    payload = _admin(user).get(f"/v1/admin/accounts/{_user_id(user)}/data-export").json()

    live = next(c for c in payload["conversations"] if c["conversation_id"] == cid)
    assert live["channel"] == "voice" and live["voice_mode"] == "gemini_live"
    assert [(t["role"], t["text"], t["intent"]) for t in live["turns"]] == [
        ("user", "dzień dobry, pytam o kartę", "live_speech")
    ]


def test_live_transcript_is_redacted_before_sqlite_and_survives_restart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = _client(tmp_path, monkeypatch)
    cid = _live_with_speech(user, "PESEL 44051401458 i karta 4111 1111 1111 1111")
    db_path = user.app.state.settings.conversations_db_path  # type: ignore[attr-defined]
    user.app.state.store.close()  # type: ignore[attr-defined]

    restarted = ConversationStore(db_path)
    conversation = restarted.get(cid)
    assert conversation is not None
    stored = conversation.turns[0].text
    assert "44051401458" not in stored
    assert "4111 1111 1111 1111" not in stored
    assert "[PESEL]" in stored and "[PAN]" in stored
    restarted.close()


def test_export_never_includes_another_accounts_live_conversation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = _client(tmp_path, monkeypatch)
    user_cid = _live_with_speech(user, "mowa użytkownika")
    admin = _admin(user)
    admin.headers["X-CSRF-Token"] = admin.cookies.get("sb_csrf") or ""
    admin_cid = _live_with_speech(admin, "sekret admina nie dla usera")

    exported = admin.get(f"/v1/admin/accounts/{_user_id(user)}/data-export")

    ids = {c["conversation_id"] for c in exported.json()["conversations"]}
    assert user_cid in ids and admin_cid not in ids
    assert "sekret admina nie dla usera" not in exported.text


def test_admin_delete_removes_the_live_conversation_and_closes_its_endpoints(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = _client(tmp_path, monkeypatch)
    cid = _live_with_speech(user, "do usunięcia")

    assert _admin(user).delete(f"/v1/admin/conversations/{cid}").status_code == 204

    assert user.app.state.store.get(cid) is None  # type: ignore[attr-defined]
    assert (
        user.post(f"/v1/live/{cid}/transcript", json={"role": "user", "text": "x"}).status_code
        == 404
    )
    assert user.post(f"/v1/live/{cid}/ask", json={"query": "karta"}).status_code == 404


def test_deleting_all_account_conversations_removes_live_ones_too(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = _client(tmp_path, monkeypatch)
    cid = _live_with_speech(user, "mowa")

    wiped = _admin(user).delete(f"/v1/admin/accounts/{_user_id(user)}/conversations")

    assert cid in wiped.json()["deleted_conversation_ids"]
    assert user.app.state.store.get(cid) is None  # type: ignore[attr-defined]


def test_expired_live_conversation_is_purged_with_the_same_ttl_as_transcripts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = _client(tmp_path, monkeypatch, retention_transcript_days=90)
    cid = _live_with_speech(user, "stara rozmowa")
    conversation = user.app.state.store.get(cid)  # type: ignore[attr-defined]
    conversation.created_at = (datetime.now(UTC) - timedelta(days=100)).isoformat()

    purged: Any = _admin(user).post("/v1/admin/retention/purge")

    assert purged.status_code == 200
    assert user.app.state.store.get(cid) is None  # type: ignore[attr-defined]
    assert (
        user.post(f"/v1/live/{cid}/transcript", json={"role": "user", "text": "x"}).status_code
        == 404
    )
