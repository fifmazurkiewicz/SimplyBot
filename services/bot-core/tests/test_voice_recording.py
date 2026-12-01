"""VA-08: nagranie rozmowy głosowej — zapis i odczyt admina."""

from __future__ import annotations

from pathlib import Path

from bot_core.classifier import StubClassifier
from bot_core.main import create_app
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


def test_voice_recording_put_and_admin_playback(tmp_path: Path) -> None:
    app = create_app(settings(tmp_path), classifier=StubClassifier())
    seed_accounts(app)
    user = TestClient(app)
    login(user, USER_LOGIN, USER_PASSWORD)
    admin = TestClient(app)
    login(admin, ADMIN_LOGIN, ADMIN_PASSWORD)

    conversation_id = user.post("/v1/conversations", json={"channel": "voice"}).json()[
        "conversation_id"
    ]
    audio = b"INBOUND-HELLO-OUTBOUND"
    assert (
        user.put(
            f"/v1/conversations/{conversation_id}/recording",
            content=audio,
            headers={"Content-Type": "application/octet-stream"},
        ).status_code
        == 204
    )
    assert (
        user.put(f"/v1/conversations/{conversation_id}/recording", content=audio).status_code == 204
    )

    text_id = user.post("/v1/conversations", json={"channel": "text"}).json()["conversation_id"]
    assert (
        user.put(
            f"/v1/conversations/{text_id}/recording",
            content=b"x",
        ).status_code
        == 409
    )

    detail = admin.get(f"/v1/admin/conversations/{conversation_id}").json()
    assert detail["has_recording"] is True

    download = admin.get(f"/v1/admin/conversations/{conversation_id}/recording")
    assert download.status_code == 200
    assert download.content == audio
    assert download.headers["content-type"].startswith("application/octet-stream")

    assert admin.get(f"/v1/admin/conversations/{text_id}/recording").status_code == 404
