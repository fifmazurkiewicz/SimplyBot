"""Konsola logów admina: dostęp, korelacja tur, źródła zdalne i strumień SSE."""

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from bot_core.log_sources import RAGGER_FORBIDDEN, LogSources, Upstream
from bot_core.ragger_client import HttpRaggerClient
from fastapi.testclient import TestClient

from .auth_helpers import authed_client, settings

PATHS = [
    f"/v1/admin/logs/{service}{suffix}"
    for service in ("bot-core", "voice-gateway", "mock-bank", "ragger")
    for suffix in ("", "/stream")
]


def _turn(client: TestClient, text: str) -> str:
    created = client.post("/v1/conversations", json={"channel": "text"}).json()
    conversation_id: str = created["conversation_id"]
    response = client.post(f"/v1/conversations/{conversation_id}/turns", json={"text": text})
    assert response.status_code == 200
    return conversation_id


def _upstream(client: TestClient, service: str, handler: Any, url: str) -> None:
    http = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://upstream")
    app: Any = client.app
    sources: LogSources = app.state.log_sources
    sources.upstreams[service] = Upstream(url, http=http)


@pytest.mark.parametrize("path", PATHS)
def test_regular_user_and_anonymous_cannot_read_logs(tmp_path: Path, path: str) -> None:
    user = authed_client(tmp_path, role="user")
    assert user.get(path).status_code == 403
    user.cookies.clear()
    assert user.get(path).status_code == 401


def test_turn_logs_carry_conversation_turn_and_request_ids(tmp_path: Path) -> None:
    client = authed_client(tmp_path)
    conversation_id = _turn(client, "Ile kosztuje wypłata z bankomatu za granicą?")
    items = client.get(
        "/v1/admin/logs/bot-core", params={"conversation_id": conversation_id}
    ).json()["items"]
    by_msg = {item["msg"]: item for item in items}
    finished = by_msg["turn finished"]
    assert finished["turn_id"] == "0"
    assert finished["request_id"] == by_msg["turn started"]["request_id"]
    access = next(i for i in items if i["logger"] == "http" and i["msg"].endswith("/turns"))
    assert access["status"] == 200
    assert isinstance(access["duration_ms"], int)
    assert access["request_id"] == finished["request_id"]


def test_unsafe_request_id_from_the_caller_is_replaced(tmp_path: Path) -> None:
    client = authed_client(tmp_path)
    good = client.get("/v1/me", headers={"X-Request-Id": "abc-123"})
    assert good.headers["x-request-id"] == "abc-123"
    bad = client.get("/v1/me", headers={"X-Request-Id": "x y<script>"})
    assert bad.headers["x-request-id"] != "x y<script>"


def test_ragger_gets_the_same_request_and_conversation_id_as_the_turn(tmp_path: Path) -> None:
    seen: list[httpx.Headers] = []

    def ragger(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers)
        return httpx.Response(500)

    http = httpx.AsyncClient(transport=httpx.MockTransport(ragger), base_url="http://ragger")
    client = authed_client(tmp_path, knowledge_client=HttpRaggerClient(http))
    conversation_id = _turn(client, "Ile kosztuje wypłata z bankomatu za granicą?")
    logs = client.get(
        "/v1/admin/logs/bot-core", params={"conversation_id": conversation_id}
    ).json()["items"]
    finished = next(item for item in logs if item["msg"] == "turn finished")
    assert seen
    assert seen[0]["x-conversation-id"] == conversation_id
    assert seen[0]["x-request-id"] == finished["request_id"]


@pytest.mark.parametrize("code", [403, 404])
def test_ragger_without_logs_scope_is_explained_not_failed(tmp_path: Path, code: int) -> None:
    client = authed_client(tmp_path)
    _upstream(client, "ragger", lambda _r: httpx.Response(code), "/v1/admin/logs")
    response = client.get("/v1/admin/logs/ragger")
    assert response.status_code == 200
    assert response.json() == {
        "service": "ragger",
        "status": "forbidden",
        "detail": RAGGER_FORBIDDEN,
        "items": [],
    }


def test_upstream_entries_are_normalized_filtered_and_scrubbed(tmp_path: Path) -> None:
    rows = [
        {"timestamp": "t1", "level": "info", "message": "search", "request_id": "r1", "k": 3},
        {"ts": "t2", "level": "error", "msg": "Bearer abcdefgh12345678", "request_id": "r2"},
    ]
    client = authed_client(tmp_path)
    _upstream(
        client, "ragger", lambda _r: httpx.Response(200, json={"items": rows}), "/v1/admin/logs"
    )
    body = client.get("/v1/admin/logs/ragger", params={"request_id": "r1"}).json()
    assert [(i["msg"], i["level"], i["details"]) for i in body["items"]] == [
        ("search", "INFO", {"k": 3})
    ]
    everything = client.get("/v1/admin/logs/ragger").text
    assert "abcdefgh12345678" not in everything


def test_unconfigured_and_dead_sources_report_their_status(tmp_path: Path) -> None:
    client = authed_client(tmp_path)
    assert client.get("/v1/admin/logs/voice-gateway").json()["status"] == "not_configured"

    def dead(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    _upstream(client, "mock-bank", dead, "http://upstream/internal/logs")
    assert client.get("/v1/admin/logs/mock-bank").json()["status"] == "unavailable"


def _events(text: str) -> list[tuple[str, dict[str, Any]]]:
    events = []
    for block in text.replace("\r\n", "\n").split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.split("\n") if ": " in line)
        if "event" in fields:
            events.append((fields["event"], json.loads(fields["data"])))
    return events


def test_stream_sends_each_entry_once_and_ends_so_the_client_reconnects(tmp_path: Path) -> None:
    client = authed_client(tmp_path)
    app: Any = client.app
    app.state.log_stream_max_s = 1.5
    app.state.log_sources._buffer.append(
        {"level": "INFO", "msg": "once", "conversation_id": "conv-stream"}
    )
    response = client.get(
        "/v1/admin/logs/bot-core/stream", params={"conversation_id": "conv-stream"}
    )
    events = _events(response.text)
    assert [name for name, _ in events] == ["status", "logs", "end"]
    assert [item["msg"] for item in events[1][1]["items"]] == ["once"]


def test_live_stream_does_not_keep_an_idle_admin_session_alive(tmp_path: Path) -> None:
    client = authed_client(tmp_path)
    app: Any = client.app
    app.state.log_stream_max_s = 0.0
    token = client.cookies.get("sb_session")
    assert token
    before = app.state.accounts.get_session(token).last_seen_at
    assert client.get("/v1/admin/logs/bot-core/stream").status_code == 200
    assert app.state.accounts.get_session(token).last_seen_at == before


def test_stream_stops_when_the_admin_session_is_gone(tmp_path: Path) -> None:
    client = authed_client(tmp_path, app_settings=settings(tmp_path))
    app: Any = client.app
    app.state.log_stream_max_s = 30.0

    def revoke(_request: httpx.Request) -> httpx.Response:
        app.state.accounts.delete_session(client.cookies.get("sb_session"))
        return httpx.Response(200, json={"items": []})

    _upstream(client, "mock-bank", revoke, "http://upstream/internal/logs")
    events = _events(client.get("/v1/admin/logs/mock-bank/stream").text)
    assert [name for name, _ in events] == ["status", "end"]
