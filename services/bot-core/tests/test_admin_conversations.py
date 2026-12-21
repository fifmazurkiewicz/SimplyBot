"""CORE-12: lista i detal rozmów dla admina (API, bez UI)."""

from __future__ import annotations

import json
from pathlib import Path

from bot_core.classifier import Classification, StubClassifier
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
from .test_escalation import ScriptedClassifier


def _parse_sse(body: str) -> list[tuple[str, dict[str, object] | None]]:
    events: list[tuple[str, dict[str, object] | None]] = []
    for block in body.strip().split("\n\n"):
        name: str = "message"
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


def _clients(tmp_path: Path) -> tuple[TestClient, TestClient]:
    app = create_app(settings(tmp_path), classifier=StubClassifier())
    seed_accounts(app)
    admin = TestClient(app)
    login(admin, ADMIN_LOGIN, ADMIN_PASSWORD)
    user = TestClient(app)
    login(user, USER_LOGIN, USER_PASSWORD)
    return admin, user


def test_list_requires_admin(tmp_path: Path) -> None:
    admin, user = _clients(tmp_path)
    assert user.get("/v1/admin/conversations").status_code == 403
    assert admin.get("/v1/admin/conversations").status_code == 200


def test_list_and_detail_include_channel_summary_turns_and_citations(tmp_path: Path) -> None:
    admin, user = _clients(tmp_path)

    created = user.post("/v1/conversations", json={"channel": "text"})
    assert created.status_code == 201
    conversation_id = created.json()["conversation_id"]

    turn = user.post(
        f"/v1/conversations/{conversation_id}/turns",
        json={"text": "Ile kosztuje wypłata z bankomatu za granicą?"},
    )
    assert turn.status_code == 200
    final = _parse_sse(turn.text)[-1][1]
    assert final is not None and final.get("citations")

    listed = admin.get("/v1/admin/conversations")
    assert listed.status_code == 200
    items = listed.json()["conversations"]
    assert len(items) == 1
    row = items[0]
    assert row["conversation_id"] == conversation_id
    assert row["channel"] == "text"
    assert row["escalated"] is False
    assert "created_at" in row and "T" in row["created_at"]
    assert "bankomatu" in row["summary"]

    detail = admin.get(f"/v1/admin/conversations/{conversation_id}")
    assert detail.status_code == 200
    body = detail.json()
    assert body["ended"] is False
    assert body["escalated"] is False
    roles = [t["role"] for t in body["turns"]]
    assert roles[0] == "user" and "bot" in roles
    bot = next(t for t in body["turns"] if t["role"] == "bot" and t.get("citations"))
    assert bot["intent"]
    assert bot["citations"][0]["doc_id"]
    assert bot["citations"][0]["title"]
    assert bot["citations"][0]["locator"]
    assert isinstance(bot.get("ragger_response"), dict)
    assert bot["ragger_response"].get("results")
    assert body["trace_id"] == conversation_id
    assert "langfuse_url" not in body  # bez kluczy Langfuse


def test_detail_includes_langfuse_url_when_keys_configured(tmp_path: Path) -> None:
    app = create_app(
        settings(
            tmp_path,
            LANGFUSE_PUBLIC_KEY="pk-lf-synthetic",
            LANGFUSE_SECRET_KEY="sk-lf-synthetic",
            LANGFUSE_HOST="https://cloud.langfuse.com",
        ),
        classifier=StubClassifier(),
    )
    seed_accounts(app)
    admin = TestClient(app)
    login(admin, ADMIN_LOGIN, ADMIN_PASSWORD)
    user = TestClient(app)
    login(user, USER_LOGIN, USER_PASSWORD)
    conversation_id = user.post("/v1/conversations", json={"channel": "text"}).json()[
        "conversation_id"
    ]
    # Bez tur nie ma jeszcze śladu, więc nie ma też linku.
    assert "langfuse_url" not in admin.get(f"/v1/admin/conversations/{conversation_id}").json()
    user.headers["X-CSRF-Token"] = user.cookies.get("sb_csrf") or ""
    app.state.turn_deps.tracer._submit = lambda *_args: None  # bez sieci
    user.post(
        f"/v1/conversations/{conversation_id}/turns",
        json={"text": "dzień dobry"},
        headers={"X-Request-Id": "c" * 32},
    )
    body = admin.get(f"/v1/admin/conversations/{conversation_id}").json()
    assert body["trace_id"] == conversation_id
    assert body["langfuse_url"] == f"https://cloud.langfuse.com/trace/{'c' * 32}"


def test_escalated_flag_and_reason_on_detail(tmp_path: Path) -> None:
    app = create_app(
        settings(tmp_path),
        classifier=ScriptedClassifier(
            [("konsultant", Classification(intent="human_agent", route="escalation"))]
        ),
    )
    seed_accounts(app)
    admin = TestClient(app)
    login(admin, ADMIN_LOGIN, ADMIN_PASSWORD)
    user = TestClient(app)
    login(user, USER_LOGIN, USER_PASSWORD)

    conversation_id = user.post("/v1/conversations", json={"channel": "voice"}).json()[
        "conversation_id"
    ]
    turn = user.post(
        f"/v1/conversations/{conversation_id}/turns",
        json={"text": "Połącz z konsultantem"},
    )
    assert turn.status_code == 200

    listed = admin.get("/v1/admin/conversations").json()["conversations"]
    assert listed[0]["channel"] == "voice"
    assert listed[0]["escalated"] is True

    detail = admin.get(f"/v1/admin/conversations/{conversation_id}").json()
    assert detail["escalated"] is True
    assert detail["escalation_reason"] == "human_agent"
    assert detail["ended"] is True


def test_detail_unknown_is_404(tmp_path: Path) -> None:
    admin, _user = _clients(tmp_path)
    assert admin.get("/v1/admin/conversations/missing").status_code == 404


def test_admin_sees_conversations_owned_by_other_users(tmp_path: Path) -> None:
    admin, user = _clients(tmp_path)
    conversation_id = user.post("/v1/conversations", json={"channel": "text"}).json()[
        "conversation_id"
    ]
    items = admin.get("/v1/admin/conversations").json()["conversations"]
    assert items[0]["conversation_id"] == conversation_id
    assert admin.get(f"/v1/admin/conversations/{conversation_id}").status_code == 200


def test_list_filters_by_channel_text_or_voice(tmp_path: Path) -> None:
    admin, user = _clients(tmp_path)
    text_id = user.post("/v1/conversations", json={"channel": "text"}).json()["conversation_id"]
    voice_id = user.post("/v1/conversations", json={"channel": "voice"}).json()["conversation_id"]

    all_items = admin.get("/v1/admin/conversations").json()["conversations"]
    assert {row["conversation_id"] for row in all_items} == {text_id, voice_id}

    text_only = admin.get("/v1/admin/conversations", params={"channel": "text"}).json()[
        "conversations"
    ]
    assert [row["conversation_id"] for row in text_only] == [text_id]
    assert text_only[0]["channel"] == "text"

    voice_only = admin.get("/v1/admin/conversations", params={"channel": "voice"}).json()[
        "conversations"
    ]
    assert [row["conversation_id"] for row in voice_only] == [voice_id]
    assert voice_only[0]["channel"] == "voice"

    assert admin.get("/v1/admin/conversations", params={"channel": "fax"}).status_code == 422
