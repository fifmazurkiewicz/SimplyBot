"""OPS-02: retencja, kaskadowe usuwanie, eksport bez cudzych danych."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from bot_core.classifier import StubClassifier
from bot_core.conversations import ConversationStore
from bot_core.escalation.store import EscalationStore, TranscriptLine
from bot_core.main import create_app
from bot_core.retention import is_older_than
from fastapi import FastAPI
from fastapi.testclient import TestClient

from .auth_helpers import (
    ADMIN_LOGIN,
    ADMIN_PASSWORD,
    USER_LOGIN,
    USER_PASSWORD,
    login,
    seed_accounts,
    settings,
)


def _clients(tmp_path: Path, **overrides: Any) -> tuple[TestClient, TestClient, FastAPI]:
    app = create_app(settings(tmp_path, **overrides), classifier=StubClassifier())
    seed_accounts(app)
    admin = TestClient(app)
    login(admin, ADMIN_LOGIN, ADMIN_PASSWORD)
    user = TestClient(app)
    login(user, USER_LOGIN, USER_PASSWORD)
    return admin, user, app


def test_is_older_than_respects_zero_days() -> None:
    old = (datetime.now(UTC) - timedelta(days=400)).isoformat()
    assert is_older_than(old, days=0) is False
    assert is_older_than(old, days=90) is True


def test_purge_removes_expired_conversation_keeps_fresh_recording_policy(
    tmp_path: Path,
) -> None:
    admin, user, app = _clients(
        tmp_path, conversation_retention_days=90, retention_recording_days=30
    )
    store: ConversationStore = app.state.store
    # Dwie rozmowy najpierw (create nie może odpalać purge na już postarzonych).
    old_id = user.post("/v1/conversations", json={"channel": "text"}).json()["conversation_id"]
    mid_id = user.post("/v1/conversations", json={"channel": "text"}).json()["conversation_id"]
    old = store.get(old_id)
    mid = store.get(mid_id)
    assert old is not None and mid is not None
    old.created_at = (datetime.now(UTC) - timedelta(days=100)).isoformat()
    old.set_recording(b"RIFF-fake", "audio/wav")
    mid.created_at = (datetime.now(UTC) - timedelta(days=40)).isoformat()
    mid.set_recording(b"older-rec", "audio/wav")

    purged = admin.post("/v1/admin/retention/purge")
    assert purged.status_code == 200
    body = purged.json()
    assert body["conversations_removed"] == 1
    assert body["recordings_cleared"] == 1
    assert store.get(old_id) is None
    kept = store.get(mid_id)
    assert kept is not None
    assert kept.recording is None  # >30 dni → nagranie znika, transkrypt zostaje
    assert admin.get(f"/v1/admin/conversations/{mid_id}").status_code == 200
    assert admin.get(f"/v1/admin/conversations/{mid_id}/recording").status_code == 404


def test_delete_cascades_escalation_recording_and_debug(tmp_path: Path) -> None:
    admin, user, app = _clients(tmp_path)
    store: ConversationStore = app.state.store
    esc: EscalationStore = app.state.escalation_store
    created = user.post("/v1/conversations", json={"channel": "text"})
    cid = created.json()["conversation_id"]
    conv = store.get(cid)
    assert conv is not None
    conv.set_recording(b"pcm", "application/octet-stream")
    conv.add_stored_turn("user", "cześć")
    conv.add_stored_turn("bot", "dzień dobry", debug_trace={"outcome": {"reason": "meta"}})
    esc.create(
        conversation_id=cid,
        reason="fraud",
        summary="test",
        transcript=[TranscriptLine("user", "x")],
        channel="text",
        persona_id=conv.persona_id,
    )
    assert esc.for_conversation(cid) is not None

    assert admin.delete(f"/v1/admin/conversations/{cid}").status_code == 204
    assert store.get(cid) is None
    assert esc.for_conversation(cid) is None
    assert admin.get(f"/v1/admin/conversations/{cid}").status_code == 404
    assert admin.get(f"/v1/admin/conversations/{cid}/debug").status_code == 404
    assert admin.get(f"/v1/admin/conversations/{cid}/recording").status_code == 404


def test_export_excludes_other_accounts_conversations(tmp_path: Path) -> None:
    admin, user, app = _clients(tmp_path)
    accounts = app.state.accounts
    admin_acct = accounts.get_by_login(ADMIN_LOGIN)
    user_acct = accounts.get_by_login(USER_LOGIN)
    assert admin_acct is not None and user_acct is not None

    user_conv = user.post("/v1/conversations", json={"channel": "text"})
    user_cid = user_conv.json()["conversation_id"]
    user.post(f"/v1/conversations/{user_cid}/turns", json={"text": "Ile kosztuje karta?"})

    admin_client = TestClient(app)
    login(admin_client, ADMIN_LOGIN, ADMIN_PASSWORD)
    admin_conv = admin_client.post("/v1/conversations", json={"channel": "text"})
    admin_cid = admin_conv.json()["conversation_id"]
    admin_client.post(
        f"/v1/conversations/{admin_cid}/turns", json={"text": "sekret admina nie dla usera"}
    )

    exported = admin.get(f"/v1/admin/accounts/{user_acct.id}/data-export")
    assert exported.status_code == 200
    payload = exported.json()
    assert payload["owner_account_id"] == user_acct.id
    ids = {c["conversation_id"] for c in payload["conversations"]}
    assert user_cid in ids
    assert admin_cid not in ids
    blob = exported.text
    assert "sekret admina nie dla usera" not in blob
    assert admin_acct.id not in ids

    # Usunięcie wszystkich rozmów usera nie rusza admina.
    wiped = admin.delete(f"/v1/admin/accounts/{user_acct.id}/conversations")
    assert wiped.status_code == 200
    assert user_cid in wiped.json()["deleted_conversation_ids"]
    assert app.state.store.get(user_cid) is None
    assert app.state.store.get(admin_cid) is not None


def test_expired_conversation_turn_returns_404(tmp_path: Path) -> None:
    """REV-002: tura użytkownika też odpala purge → wygasła rozmowa znika."""
    _admin, user, app = _clients(tmp_path, conversation_retention_days=90)
    store: ConversationStore = app.state.store
    cid = user.post("/v1/conversations", json={"channel": "text"}).json()["conversation_id"]
    conv = store.get(cid)
    assert conv is not None
    conv.created_at = (datetime.now(UTC) - timedelta(days=100)).isoformat()
    turn = user.post(f"/v1/conversations/{cid}/turns", json={"text": "cześć"})
    assert turn.status_code == 404
    assert store.get(cid) is None


def test_export_and_delete_require_admin(tmp_path: Path) -> None:
    _admin, user, app = _clients(tmp_path)
    user_acct = app.state.accounts.get_by_login(USER_LOGIN)
    assert user_acct is not None
    created = user.post("/v1/conversations", json={"channel": "text"})
    cid = created.json()["conversation_id"]
    assert user.get(f"/v1/admin/accounts/{user_acct.id}/data-export").status_code == 403
    assert user.delete(f"/v1/admin/conversations/{cid}").status_code == 403
    assert user.post("/v1/admin/retention/purge").status_code == 403
