"""D-148: proxy „Analizuj i reindeksuj” — uprawnienia, lista ścieżek, mapowanie błędów Raggera."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import httpx
import pytest
from bot_core.group_documents import GroupDocumentsError
from bot_core.ragger_client import HttpRaggerClient
from fastapi.testclient import TestClient

from .auth_helpers import USER_LOGIN, USER_PASSWORD, authed_client, login

PDF = b"%PDF-1.4\n%%EOF\n"


def _group(client: TestClient, name: str = "Testowa") -> str:
    response = client.post("/v1/groups", json={"name": name})
    assert response.status_code == 201, response.text
    return str(response.json()["group_id"])


def _start(client: TestClient, base: str) -> Any:
    return client.post(f"{base}/sessions", json={"max_cost_usd": 1})


def test_owner_runs_whole_flow(tmp_path: Path) -> None:
    client = authed_client(tmp_path, role="user")
    base = f"/v1/analyze-reindex/groups/{_group(client)}"
    started = _start(client, base)
    assert started.status_code == 202, started.text
    session = f"{base}/sessions/{started.json()['session_id']}"

    assert client.get(session).json()["state"] == "awaiting_answers"
    posted = client.post(f"{session}/messages", json={"content": "Dopisz", "request_plan": True})
    assert posted.status_code == 202
    plan = client.get(session).json()["plan"]

    refused = client.post(
        f"{session}/plan/approve", json={"plan_id": plan["plan_id"], "confirm_cost_usd": 0}
    )
    assert (refused.status_code, refused.json()["detail"]) == (422, "cost_not_confirmed")
    approved = client.post(
        f"{session}/plan/approve",
        json={"plan_id": plan["plan_id"], "confirm_cost_usd": plan["estimate"]["cost_usd_max"]},
    )
    assert approved.status_code == 202
    for _ in range(10):
        state = client.get(session).json()["state"]
    assert state == "review"

    blocked = client.post(f"{session}/publish", json={"confirm": True})
    assert blocked.json()["detail"] == "flagged_items_unresolved"
    stale = client.patch(f"{session}/items/i1", json={"text": "x", "base_revision": 1})
    assert (stale.status_code, stale.json()["detail"]) == (409, "revision_conflict")
    assert client.patch(f"{session}/items/i2", json={"status": "rejected"}).status_code == 200
    assert client.post(f"{session}/publish", json={"confirm": True}).json()["state"] == "published"
    assert client.post(f"{session}/rollback").json()["state"] == "rolled_back"


def test_member_and_stranger_cannot_touch_group_sessions(tmp_path: Path) -> None:
    client = authed_client(tmp_path, role="admin")
    group = _group(client)
    base = f"/v1/analyze-reindex/groups/{group}"
    login(client, USER_LOGIN, USER_PASSWORD)
    assert _start(client, base).status_code == 404  # obca grupa: bez ujawniania
    assert client.get(f"{base}/sessions").status_code == 404

    groups = client.app.state.doc_groups  # type: ignore[attr-defined]
    account = client.app.state.accounts.get_by_login(USER_LOGIN)  # type: ignore[attr-defined]
    groups.add_member(group, account.id)
    assert _start(client, base).status_code == 403
    assert client.get(f"{base}/sessions").status_code == 403


def test_post_without_csrf_is_refused(tmp_path: Path) -> None:
    client = authed_client(tmp_path, role="user")
    base = f"/v1/analyze-reindex/groups/{_group(client)}"
    del client.headers["X-CSRF-Token"]
    assert _start(client, base).status_code == 403


def test_document_session_requires_document_in_managed_group(tmp_path: Path) -> None:
    client = authed_client(tmp_path, role="user")
    mine, other = _group(client, "Moja"), _group(client, "Druga")
    upload = client.post(
        f"/v1/group-documents?group_id={mine}",
        files={"file": ("wzorzec.pdf", PDF, "application/pdf")},
    )
    doc_id = upload.json()["documents"][0]["doc_id"]

    good = f"/v1/analyze-reindex/groups/{mine}/documents/{doc_id}"
    wrong = f"/v1/analyze-reindex/groups/{other}/documents/{doc_id}"
    assert _start(client, wrong).status_code == 404
    started = _start(client, good)
    assert started.status_code == 202, started.text
    assert started.json()["scope"] == "document"


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "sessions/abc/unknown"),
        ("PUT", "sessions"),
        ("DELETE", "sessions"),
        ("GET", "sessions/abc/../../../documents"),
    ],
)
def test_only_contract_paths_are_forwarded(tmp_path: Path, method: str, path: str) -> None:
    client = authed_client(tmp_path, role="user")
    group = _group(client)
    response = client.request(method, f"/v1/analyze-reindex/groups/{group}/{path}")
    assert response.status_code in (404, 405)


def test_user_cannot_choose_models(tmp_path: Path) -> None:
    client = authed_client(tmp_path, role="user")
    response = client.post(
        f"/v1/analyze-reindex/groups/{_group(client)}/sessions",
        json={"max_cost_usd": 1, "model": "drogi/model"},
    )
    assert response.status_code == 422


@pytest.mark.parametrize(
    ("upstream", "body", "status", "code"),
    [
        (401, {"error": "unauthorized"}, 502, "ragger_unavailable"),
        (500, {"error": "boom"}, 502, "ragger_unavailable"),
        (402, {"error": "cost_limit_reached"}, 402, "cost_limit_reached"),
        (404, {"error": "feature_disabled"}, 404, "feature_disabled"),
        (409, {"error": "<b>nie kod</b>"}, 409, "analyze_reindex_failed"),
    ],
)
def test_ragger_errors_are_mapped(
    upstream: int, body: dict[str, str], status: int, code: str
) -> None:
    transport = httpx.MockTransport(lambda _request: httpx.Response(upstream, json=body))

    async def run() -> None:
        async with httpx.AsyncClient(transport=transport, base_url="http://ragger") as http:
            client = HttpRaggerClient(http)
            with pytest.raises(GroupDocumentsError) as caught:
                await client.request("GET", "/x", params={}, body=None)
            assert (caught.value.status_code, caught.value.code) == (status, code)
            with pytest.raises(GroupDocumentsError) as opened:
                await client.stream("/x/events", params={}, last_event_id=None)
            assert opened.value.status_code == status

    asyncio.run(run())


def test_events_are_passed_through_with_resume_header() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, content=b"id: 4\nevent: change\ndata: {}\n\n")

    async def run() -> bytes:
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport, base_url="http://ragger") as http:
            stream = await HttpRaggerClient(http).stream(
                "/x/events", params={"after_seq": "3"}, last_event_id="3"
            )
            return b"".join([chunk async for chunk in stream])

    assert asyncio.run(run()).startswith(b"id: 4")
    assert seen[0].headers["last-event-id"] == "3"
    assert seen[0].url.params["after_seq"] == "3"
