"""API admina: GET/PUT /v1/admin/settings/prompts (authz + persistencja)."""

from __future__ import annotations

from pathlib import Path

from bot_core.prompts import ANSWER_TEXT, ANSWER_VOICE
from fastapi.testclient import TestClient

from .auth_helpers import authed_client


def test_get_prompts_requires_admin(tmp_path: Path) -> None:
    user = authed_client(tmp_path, role="user")
    r = user.get("/v1/admin/settings/prompts")
    assert r.status_code == 403
    assert r.json()["detail"]["error"]["code"] == "forbidden"


def test_get_prompts_unauthenticated(tmp_path: Path) -> None:
    from bot_core.main import create_app

    from .auth_helpers import settings as auth_settings

    app = create_app(auth_settings(tmp_path))
    client = TestClient(app)
    r = client.get("/v1/admin/settings/prompts")
    assert r.status_code == 401


def test_admin_get_default_prompts(tmp_path: Path) -> None:
    admin = authed_client(tmp_path, role="admin")
    r = admin.get("/v1/admin/settings/prompts")
    assert r.status_code == 200
    body = r.json()
    assert body["text"] == ANSWER_TEXT
    assert body["voice"] == ANSWER_VOICE
    assert body["text_is_custom"] is False
    assert body["voice_is_custom"] is False
    assert body["defaults"]["text"] == ANSWER_TEXT


def test_admin_put_and_reset_prompts(tmp_path: Path) -> None:
    admin = authed_client(tmp_path, role="admin")
    r = admin.put(
        "/v1/admin/settings/prompts",
        json={"text": "Prompt czatu custom.", "voice": "Prompt głosu custom."},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["text"] == "Prompt czatu custom."
    assert body["voice"] == "Prompt głosu custom."
    assert body["text_is_custom"] is True
    assert body["voice_is_custom"] is True

    again = authed_client(tmp_path, role="admin")
    persisted = again.get("/v1/admin/settings/prompts").json()
    assert persisted["text"] == "Prompt czatu custom."

    reset = admin.put(
        "/v1/admin/settings/prompts",
        json={"reset_text": True, "reset_voice": True},
    )
    assert reset.status_code == 200
    assert reset.json()["text"] == ANSWER_TEXT
    assert reset.json()["voice"] == ANSWER_VOICE
    assert reset.json()["text_is_custom"] is False


def test_user_cannot_put_prompts(tmp_path: Path) -> None:
    user = authed_client(tmp_path, role="user")
    r = user.put("/v1/admin/settings/prompts", json={"text": "hack"})
    assert r.status_code == 403
