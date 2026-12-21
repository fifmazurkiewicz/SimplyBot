"""D-122: rozmowy i ich ślad przeżywają restart bot-core."""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from bot_core.classifier import Classification, StubClassifier
from bot_core.conversations import ConversationStore, PendingClarification
from bot_core.main import create_app
from fastapi.testclient import TestClient

from .auth_helpers import (
    ADMIN_LOGIN,
    ADMIN_PASSWORD,
    USER_LOGIN,
    USER_PASSWORD,
    login,
    seed_accounts,
)


def test_store_restart_preserves_text_voice_debug_and_recording(tmp_path: Path) -> None:
    db_path = tmp_path / "conversations.sqlite"
    first = ConversationStore(str(db_path))
    text = first.create("text", "pers_lena", "default", owner_account_id="owner-1")
    text.append_turn("user", "Mój PESEL [REDACTED]")
    text.add_stored_turn("user", "Mój PESEL [REDACTED]", latency_ms={"client": 12})
    text.add_stored_turn(
        "bot",
        "Dane zostały zredagowane.",
        intent="security_refusal",
        debug_trace={"outcome": {"reason": "guardrail"}},
    )
    text.product_id = "pko_konto_za_zero"
    text.pending_clarification = PendingClarification(
        question="Ile kosztuje przelew?",
        bot_text="O który produkt chodzi?",
        classification=Classification(intent="fee_info", route="knowledge", cost_usd=None),
    )
    voice = first.create("voice", "pers_marek", "default", owner_account_id="owner-1")
    voice.voice_mode = "chained_elevenlabs"
    voice.set_recording(b"RIFF-synthetic-audio", "audio/wav")
    voice.add_stored_turn("user", "syntetyczny transkrypt", intent="live_speech")
    first.close()

    restarted = ConversationStore(str(db_path))
    loaded_text = restarted.get(text.conversation_id)
    loaded_voice = restarted.get(voice.conversation_id)
    assert loaded_text is not None and loaded_voice is not None
    assert loaded_text.transcript[0].text == "Mój PESEL [REDACTED]"
    assert loaded_text.turns[-1].debug_trace == {"outcome": {"reason": "guardrail"}}
    assert loaded_text.product_id == "pko_konto_za_zero"
    assert loaded_text.pending_clarification is not None
    assert loaded_text.pending_clarification.classification.intent == "fee_info"
    assert loaded_voice.channel == "voice"
    assert loaded_voice.voice_mode == "chained_elevenlabs"
    assert loaded_voice.recording == b"RIFF-synthetic-audio"
    assert loaded_voice.recording_media_type == "audio/wav"
    restarted.close()


def test_application_restart_keeps_conversation_in_admin_list(tmp_path: Path) -> None:
    from .auth_helpers import settings

    app_settings = settings(tmp_path)
    first_app = create_app(app_settings, classifier=StubClassifier())
    seed_accounts(first_app)
    user = TestClient(first_app)
    login(user, USER_LOGIN, USER_PASSWORD)
    created = user.post("/v1/conversations", json={"channel": "text"})
    conversation_id = created.json()["conversation_id"]
    turn = user.post(
        f"/v1/conversations/{conversation_id}/turns",
        json={"text": "Ile kosztuje wypłata z bankomatu?"},
    )
    assert turn.status_code == 200
    first_app.state.store.close()

    restarted_app = create_app(app_settings, classifier=StubClassifier())
    seed_accounts(restarted_app)
    admin = TestClient(restarted_app)
    login(admin, ADMIN_LOGIN, ADMIN_PASSWORD)
    listed = admin.get("/v1/admin/conversations")
    assert listed.status_code == 200
    assert [row["conversation_id"] for row in listed.json()["conversations"]] == [conversation_id]
    detail = admin.get(f"/v1/admin/conversations/{conversation_id}")
    assert detail.status_code == 200
    assert any(turn["role"] == "bot" for turn in detail.json()["turns"])
    debug = admin.get(f"/v1/admin/conversations/{conversation_id}/debug")
    assert debug.status_code == 200
    assert debug.json()["turns"][0]["debug"] is not None
    restarted_app.state.store.close()


def test_application_startup_removes_conversation_older_than_retention(tmp_path: Path) -> None:
    from .auth_helpers import settings

    app_settings = settings(tmp_path, conversation_retention_days=30)
    first_app = create_app(app_settings, classifier=StubClassifier())
    seed_accounts(first_app)
    user = TestClient(first_app)
    login(user, USER_LOGIN, USER_PASSWORD)
    conversation_id = user.post("/v1/conversations", json={"channel": "text"}).json()[
        "conversation_id"
    ]
    conversation = first_app.state.store.get(conversation_id)
    assert conversation is not None
    conversation.created_at = (datetime.now(UTC) - timedelta(days=31)).isoformat()
    first_app.state.store.close()

    restarted_app = create_app(app_settings, classifier=StubClassifier())
    assert restarted_app.state.store.get(conversation_id) is None
    restarted_app.state.store.close()


def test_mutation_after_delete_cannot_restore_conversation(tmp_path: Path) -> None:
    db_path = tmp_path / "conversations.sqlite"
    store = ConversationStore(str(db_path))
    conversation = store.create("text", "pers_lena", None, owner_account_id="owner-1")
    conversation_id = conversation.conversation_id

    assert store.delete(conversation_id) is conversation
    conversation.add_stored_turn("user", "spóźniona tura trwającego requestu")
    conversation.ended = True
    store.close()

    restarted = ConversationStore(str(db_path))
    assert restarted.get(conversation_id) is None
    restarted.close()


def test_periodic_retention_removes_expired_conversation_without_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from bot_core import main

    from .auth_helpers import settings

    monkeypatch.setattr(main, "RETENTION_PURGE_INTERVAL_S", 0.01)
    app = create_app(
        settings(tmp_path, conversation_retention_days=30), classifier=StubClassifier()
    )
    with TestClient(app):
        conversation = app.state.store.create("text", "pers_lena", None, owner_account_id="owner-1")
        conversation.created_at = (datetime.now(UTC) - timedelta(days=31)).isoformat()
        time.sleep(0.05)
        assert app.state.store.get(conversation.conversation_id) is None
