"""D-148: proxy „Analizuj i reindeksuj” — uprawnienia, lista ścieżek, mapowanie błędów Raggera."""

from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import Any
from uuid import uuid4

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


def test_proxy_passes_warnings_and_failure_reason_to_browser(tmp_path: Path) -> None:
    client = authed_client(tmp_path, role="user")
    base = f"/v1/analyze-reindex/groups/{_group(client)}"
    sid = _start(client, base).json()["session_id"]
    fake = client.app.state.analyze_reindex  # type: ignore[attr-defined]
    view = fake.sessions[sid].view
    fake.sessions[sid].steps.clear()

    progress = {"warnings": ["partia 3"], "uncovered_chunk_ids": {"d1": ["c1"]}}
    view |= {"state": "review", "progress": progress}
    assert client.get(f"{base}/sessions/{sid}").json()["progress"] == progress
    assert client.get(f"{base}/sessions").json()["items"][0]["progress"] == progress

    failure = {"code": "llm_unavailable", "message": "Dostawca modelu (http=402)"}
    view |= {"state": "failed", "failure": failure}
    assert client.get(f"{base}/sessions/{sid}").json()["failure"] == failure
    assert "http=402" in client.get(f"{base}/sessions/{sid}/events").text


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


def _review_session(client: TestClient, base: str) -> str:
    started = _start(client, base).json()
    session = f"{base}/sessions/{started['session_id']}"
    client.get(session)
    client.post(f"{session}/messages", json={"content": "Dopisz"})
    plan = client.get(session).json()["plan"]
    client.post(
        f"{session}/plan/approve",
        json={"plan_id": plan["plan_id"], "confirm_cost_usd": plan["estimate"]["cost_usd_max"]},
    )
    for _ in range(10):
        client.get(session)
    return session


def test_series_of_requests_authorizes_document_once(tmp_path: Path) -> None:
    client = authed_client(tmp_path, role="user")
    mine = _group(client)
    doc_id = client.post(
        f"/v1/group-documents?group_id={mine}",
        files={"file": ("wzorzec.pdf", PDF, "application/pdf")},
    ).json()["documents"][0]["doc_id"]
    documents = client.app.state.group_documents  # type: ignore[attr-defined]
    calls: list[str] = []
    original = documents.document_group_ids

    async def counting(doc: str) -> list[str]:
        calls.append(doc)
        return list(await original(doc))

    documents.document_group_ids = counting
    base = f"/v1/analyze-reindex/groups/{mine}/documents/{doc_id}"
    session = _review_session(client, base)
    for _ in range(30):
        assert client.get(f"{session}/items").status_code == 200
    assert len(calls) == 1


def test_ragger_429_reaches_ui_with_retry_after(tmp_path: Path) -> None:
    client = authed_client(tmp_path, role="user")
    mine = _group(client)
    doc_id = client.post(
        f"/v1/group-documents?group_id={mine}",
        files={"file": ("wzorzec.pdf", PDF, "application/pdf")},
    ).json()["documents"][0]["doc_id"]
    documents = client.app.state.group_documents  # type: ignore[attr-defined]
    original = documents.document_group_ids
    limited = {"on": True}

    async def throttled(doc: str) -> list[str]:
        if limited["on"]:
            raise GroupDocumentsError("rate_limited", status_code=429, retry_after=7)
        return list(await original(doc))

    documents.document_group_ids = throttled
    url = f"/v1/analyze-reindex/groups/{mine}/documents/{doc_id}/sessions"
    response = client.get(url)
    assert (response.status_code, response.headers["retry-after"]) == (429, "7")
    assert response.json()["detail"] == "rate_limited"
    limited["on"] = False  # 429 nie jest cache'owane: kolejne żądanie przechodzi
    assert client.get(url).status_code == 200


def test_denial_is_cached_only_briefly(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from bot_core.routers import analyze_reindex as router

    client = authed_client(tmp_path, role="user")
    mine = _group(client)
    documents = client.app.state.group_documents  # type: ignore[attr-defined]
    url = f"/v1/analyze-reindex/groups/{mine}/documents/{uuid4()}/sessions"
    assert client.get(url).status_code == 404
    documents._doc_group[url.split("/documents/")[1].split("/")[0]] = mine
    assert client.get(url).status_code == 404  # odmowa wciąż w krótkim cache
    now = time.monotonic()
    monkeypatch.setattr(time, "monotonic", lambda: now + router._DENIED_TTL_S + 1)
    assert client.get(url).status_code == 200


def test_ragger_429_is_mapped_with_retry_after_header() -> None:
    transport = httpx.MockTransport(
        lambda _request: httpx.Response(429, headers={"Retry-After": "9"}, json={"error": "x"})
    )

    async def run() -> None:
        async with httpx.AsyncClient(transport=transport, base_url="http://ragger") as http:
            client = HttpRaggerClient(http)
            with pytest.raises(GroupDocumentsError) as caught:
                await client.request("PATCH", "/x", params={}, body={})
            assert (caught.value.status_code, caught.value.retry_after) == (429, 9)
            with pytest.raises(GroupDocumentsError) as doc:
                await client.document_group_ids("d1")
            assert (doc.value.status_code, doc.value.code) == (429, "rate_limited")

    asyncio.run(run())


def test_bulk_accept_is_one_request_and_respects_flags(tmp_path: Path) -> None:
    client = authed_client(tmp_path, role="user")
    session = _review_session(client, f"/v1/analyze-reindex/groups/{_group(client)}")
    url = f"{session}/items/bulk"
    body = {"item_ids": ["i1", "i2", "nope"], "status": "accepted", "include_flagged": False}
    result = client.post(url, json=body)
    assert result.status_code == 200, result.text
    assert result.json()["updated"] == ["i1"]
    assert {s["item_id"]: s["reason"] for s in result.json()["skipped"]} == {
        "i2": "flagged",
        "nope": "item_not_found",
    }
    again = client.post(url, json=body | {"include_flagged": True})
    assert (
        again.json()["updated"],
        client.get(f"{session}/items").json()["counts"]["pending"],
    ) == (
        ["i2"],
        2,
    )
