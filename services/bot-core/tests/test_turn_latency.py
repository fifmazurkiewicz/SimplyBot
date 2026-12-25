"""VA-07: latencja per etap w SSE final i w metadanych tury admina."""

from __future__ import annotations

import json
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


def _parse_sse(body: str) -> list[tuple[str, dict[str, object] | None]]:
    events: list[tuple[str, dict[str, object] | None]] = []
    for block in body.strip().split("\n\n"):
        name = "message"
        data: dict[str, object] | None = None
        for line in block.splitlines():
            if line.startswith("event:"):
                name = line.removeprefix("event:").strip()
            elif line.startswith("data:"):
                parsed = json.loads(line.removeprefix("data:").strip())
                assert isinstance(parsed, dict)
                data = parsed
        events.append((name, data))
    return events


def test_final_includes_latency_ms_and_admin_turn_metadata(tmp_path: Path) -> None:
    app = create_app(settings(tmp_path), classifier=StubClassifier())
    seed_accounts(app)
    client = TestClient(app)
    login(client, USER_LOGIN, USER_PASSWORD)

    conversation_id = client.post("/v1/conversations", json={"channel": "voice"}).json()[
        "conversation_id"
    ]
    turn = client.post(
        f"/v1/conversations/{conversation_id}/turns",
        json={
            "text": "Ile kosztuje wypłata z bankomatu?",
            "client_latency_ms": {"stt_ms": 42},
        },
    )
    assert turn.status_code == 200
    final = _parse_sse(turn.text)[-1][1]
    assert final is not None
    latency = final.get("latency_ms")
    assert isinstance(latency, dict)
    assert latency.get("stt_ms") == 42
    assert "turn_total_ms" in latency

    admin = TestClient(app)
    login(admin, ADMIN_LOGIN, ADMIN_PASSWORD)
    detail = admin.get(f"/v1/admin/conversations/{conversation_id}").json()
    user_turn = next(t for t in detail["turns"] if t["role"] == "user")
    assert user_turn.get("latency_ms", {}).get("stt_ms") == 42
    bot_turn = next(t for t in detail["turns"] if t["role"] == "bot")
    assert isinstance(bot_turn.get("latency_ms"), dict)
    assert "turn_total_ms" in bot_turn["latency_ms"]


def test_gateway_tts_times_are_added_to_the_matching_turn_debug(tmp_path: Path) -> None:
    app = create_app(settings(tmp_path), classifier=StubClassifier())
    seed_accounts(app)
    client = TestClient(app)
    login(client, USER_LOGIN, USER_PASSWORD)
    conversation_id = client.post("/v1/conversations", json={"channel": "voice"}).json()[
        "conversation_id"
    ]
    base = f"/v1/conversations/{conversation_id}"
    request_id = "a" * 32
    client.post(
        f"{base}/turns",
        json={"text": "Ile kosztuje wypłata z bankomatu?"},
        headers={"X-Request-Id": request_id},
    )

    body = {"request_id": request_id, "tts_first_audio_ms": 310}
    assert client.put(f"{base}/turn-latency", json=body).status_code == 204
    other = {**body, "request_id": "b" * 32}
    assert client.put(f"{base}/turn-latency", json=other).status_code == 404
    extra = {**body, "text": "treść"}
    assert client.put(f"{base}/turn-latency", json=extra).status_code == 422
    negative = {**body, "tts_first_audio_ms": -1}
    assert client.put(f"{base}/turn-latency", json=negative).status_code == 422

    admin = TestClient(app)
    login(admin, ADMIN_LOGIN, ADMIN_PASSWORD)
    detail = admin.get(f"/v1/admin/conversations/{conversation_id}").json()
    turn = next(t for t in detail["turns"] if t["role"] == "bot")
    assert turn["latency_ms"]["tts_first_audio_ms"] == 310
    debug = admin.get(f"/v1/admin/conversations/{conversation_id}/debug").json()
    assert debug["turns"][0]["debug"]["timing"]["stages"]["tts_first_audio_ms"] == 310
