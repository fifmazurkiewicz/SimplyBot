"""CORE-13: katalog profili bota, admin, rozmowy głosowe."""

from __future__ import annotations

from pathlib import Path

from bot_core.bot_profile.catalog import load_default_profiles
from fastapi.testclient import TestClient

from .auth_helpers import authed_client


def test_list_bot_profiles_requires_auth(tmp_path: Path) -> None:
    from bot_core.main import create_app

    from .auth_helpers import settings as auth_settings

    app = create_app(auth_settings(tmp_path))
    client = TestClient(app)
    assert client.get("/v1/bot-profiles").status_code == 401


def test_user_lists_default_profiles(tmp_path: Path) -> None:
    user = authed_client(tmp_path, role="user")
    response = user.get("/v1/bot-profiles")
    assert response.status_code == 200
    body = response.json()
    assert body["default_profile_id"] == "prof_formal"
    names = {p["id"] for p in body["profiles"]}
    assert names == {"prof_formal", "prof_casual"}
    # UI pokazuje głos/tempo profilu jako wartości „z profilu” (Przywróć z profilu).
    assert all(isinstance(p["elevenlabs_voice_id"], str) for p in body["profiles"])
    assert all(0.5 <= p["speech_rate"] <= 2.0 for p in body["profiles"])


def test_unknown_profile_id_rejected_on_create(tmp_path: Path) -> None:
    client = authed_client(tmp_path)
    response = client.post(
        "/v1/conversations",
        json={"channel": "voice", "profile_id": "unknown"},
    )
    assert response.status_code == 422


def test_voice_conversation_stores_profile(tmp_path: Path) -> None:
    client = authed_client(tmp_path)
    response = client.post(
        "/v1/conversations",
        json={"channel": "voice", "profile_id": "prof_casual"},
    )
    assert response.status_code == 201
    stored = client.app.state.store.get(response.json()["conversation_id"])  # type: ignore[attr-defined]
    assert stored is not None
    assert stored.profile_id == "prof_casual"


def test_text_without_profile_uses_default(tmp_path: Path) -> None:
    client = authed_client(tmp_path)
    response = client.post("/v1/conversations", json={"channel": "text"})
    assert response.status_code == 201
    stored = client.app.state.store.get(response.json()["conversation_id"])  # type: ignore[attr-defined]
    assert stored is not None
    assert stored.profile_id == "prof_formal"


def test_profile_voice_endpoint(tmp_path: Path) -> None:
    client = authed_client(tmp_path)
    response = client.get("/v1/bot-profiles/prof_casual/voice")
    assert response.status_code == 200
    body = response.json()
    assert body["speech_rate"] == 1.08


def test_admin_get_and_put_bot_profiles(tmp_path: Path) -> None:
    admin = authed_client(tmp_path, role="admin")
    default = admin.get("/v1/admin/settings/bot-profiles")
    assert default.status_code == 200
    profiles = default.json()["profiles"]
    assert len(profiles) >= 2

    custom = load_default_profiles()
    updated = [
        {
            "id": p.id,
            "name": p.name,
            "elevenlabs_voice_id": "voice_test_1",
            "speech_rate": p.speech_rate,
            "voice_prompt": p.voice_prompt,
            "default": p.default,
        }
        for p in custom
    ]
    saved = admin.put("/v1/admin/settings/bot-profiles", json={"profiles": updated})
    assert saved.status_code == 200
    assert saved.json()["profiles"][0]["elevenlabs_voice_id"] == "voice_test_1"

    again = authed_client(tmp_path, role="admin")
    persisted = again.get("/v1/admin/settings/bot-profiles").json()
    assert persisted["profiles"][0]["elevenlabs_voice_id"] == "voice_test_1"

    reset = admin.put("/v1/admin/settings/bot-profiles", json={"reset": True})
    assert reset.status_code == 200
    assert reset.json()["profiles"][0]["elevenlabs_voice_id"] == ""


def test_user_cannot_put_bot_profiles(tmp_path: Path) -> None:
    user = authed_client(tmp_path, role="user")
    assert user.put("/v1/admin/settings/bot-profiles", json={"reset": True}).status_code == 403
