"""„Usuń z grupy”: uprawnienia, kosz zamiast purge, blokady bezpieczeństwa."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import httpx
import pytest
from bot_core.group_documents import GroupDocumentsError
from bot_core.ragger_client import HttpRaggerClient
from fastapi.testclient import TestClient

from .auth_helpers import authed_client, login, seed_accounts

SECRET = "test-second-pass-123"  # noqa: S105


def _second(client: TestClient, name: str) -> TestClient:
    seed_accounts(client.app)
    client.app.state.accounts.create_account(name, SECRET, "user")  # type: ignore[attr-defined]
    other = TestClient(client.app)
    login(other, name, SECRET)
    return other


PDF = b"%PDF-1.4\n"


def _group(client: TestClient) -> str:
    response = client.post("/v1/groups", json={"name": "Testowa"})
    assert response.status_code == 201, response.text
    return str(response.json()["group_id"])


def _upload(client: TestClient, group: str, *, finish: bool = True) -> str:
    response = client.post(
        f"/v1/group-documents?group_id={group}",
        files={"file": ("cennik.pdf", PDF, "application/pdf")},
    )
    assert response.status_code == 202, response.text
    doc = response.json()["documents"][0]
    if finish:
        client.get(f"/v1/group-documents/jobs/{doc['job_id']}?group_id={group}")
    return str(doc["doc_id"])


def _remove(client: TestClient, group: str, doc: str) -> Any:
    return client.delete(f"/v1/group-documents/{doc}?group_id={group}")


def _listed(client: TestClient, group: str) -> list[str]:
    body = client.get(f"/v1/group-documents?group_id={group}").json()
    return [d["doc_id"] for d in body["documents"]]


def _trash_calls(client: TestClient) -> list[str]:
    """Podsłuchuje kosz: które dokumenty naprawdę usunięto."""
    documents = client.app.state.group_documents  # type: ignore[attr-defined]
    calls: list[str] = []
    original = documents.trash_document

    async def spy(doc_id: str) -> None:
        calls.append(doc_id)
        await original(doc_id)

    documents.trash_document = spy
    return calls


def test_owner_removes_document_and_it_leaves_the_list(tmp_path: Path) -> None:
    client = authed_client(tmp_path, role="user")
    group = _group(client)
    doc = _upload(client, group)
    calls = _trash_calls(client)

    assert _remove(client, group, doc).status_code == 204
    assert calls == [doc]
    assert _listed(client, group) == []


def test_member_and_stranger_cannot_remove(tmp_path: Path) -> None:
    owner = authed_client(tmp_path, role="user")
    group = _group(owner)
    doc = _upload(owner, group)
    calls = _trash_calls(owner)
    member = _second(owner, "kolega")
    stranger = _second(owner, "obcy")
    added = owner.post(f"/v1/groups/{group}/members", json={"login": "kolega"})
    assert added.status_code < 300, added.text

    assert _remove(member, group, doc).status_code == 403
    assert _remove(stranger, group, doc).status_code == 404
    assert calls == []


def test_foreign_document_cannot_be_removed_through_own_group(tmp_path: Path) -> None:
    owner = authed_client(tmp_path, role="user")
    doc = _upload(owner, _group(owner))
    calls = _trash_calls(owner)
    other = _second(owner, "obcy")
    own = other.post("/v1/groups", json={"name": "Inna"}).json()["group_id"]

    assert _remove(other, own, doc).status_code == 404
    assert calls == []


def test_removal_without_csrf_is_refused(tmp_path: Path) -> None:
    client = authed_client(tmp_path, role="user")
    group = _group(client)
    doc = _upload(client, group)
    calls = _trash_calls(client)
    client.headers.pop("X-CSRF-Token")

    assert _remove(client, group, doc).status_code == 403
    assert calls == []


def test_document_in_several_groups_is_left_alone(tmp_path: Path) -> None:
    client = authed_client(tmp_path, role="user")
    group = _group(client)
    doc = _upload(client, group)
    calls = _trash_calls(client)

    async def shared(_: str) -> list[str]:
        return [group, "druga"]

    client.app.state.group_documents.document_group_ids = shared  # type: ignore[attr-defined]
    response = _remove(client, group, doc)
    assert response.status_code == 409
    assert response.json()["detail"] == "document_in_multiple_groups"
    assert calls == []


def test_document_still_indexing_is_not_removed(tmp_path: Path) -> None:
    client = authed_client(tmp_path, role="user")
    group = _group(client)
    doc = _upload(client, group, finish=False)
    calls = _trash_calls(client)

    response = _remove(client, group, doc)
    assert response.json()["detail"] == "document_not_ready"
    assert calls == []


def _scope(group: str, doc: str | None) -> str:
    scope = f"/v1/analyze-reindex/groups/{group}"
    return scope if doc is None else f"{scope}/documents/{doc}"


def _start(client: TestClient, scope: str) -> str:
    started = client.post(f"{scope}/sessions", json={"max_cost_usd": 1})
    assert started.status_code == 202, started.text
    return str(started.json()["session_id"])


def _publish(client: TestClient, scope: str) -> str:
    """Przechodzi przez całą atrapę asystenta (bez LLM) aż do publikacji."""
    session = f"{scope}/sessions/{_start(client, scope)}"
    client.get(session)
    client.post(f"{session}/messages", json={"content": "tak"})
    plan = client.get(session).json()["plan"]
    approval = {"plan_id": plan["plan_id"], "confirm_cost_usd": 1}
    assert client.post(f"{session}/plan/approve", json=approval).status_code == 202
    for _ in range(10):
        client.get(session)
    bulk = {"item_ids": ["i1", "i2", "i3", "i4"], "status": "accepted", "include_flagged": True}
    client.post(f"{session}/items/bulk", json=bulk)
    published = client.post(f"{session}/publish", json={"confirm": True})
    assert published.status_code == 200, published.text
    return session


def _analyses(client: TestClient, group: str, doc: str) -> list[dict[str, Any]]:
    response = client.get(f"/v1/group-documents/{doc}/analysis?group_id={group}")
    assert response.status_code == 200, response.text
    return list(response.json()["sessions"])


def _confirm(client: TestClient, group: str, doc: str, sessions: list[dict[str, Any]]) -> Any:
    discard = [
        f"{s['session_id']}:{'published' if s['state'] == 'published' else 'active'}"
        for s in sessions
    ]
    return client.delete(
        f"/v1/group-documents/{doc}", params={"group_id": group, "discard": discard}
    )


def _fail(client: TestClient, method: str, suffix: str = "") -> None:
    """Atrapa Raggera odmawia wybranej operacji na sesji."""
    analyze = client.app.state.analyze_reindex  # type: ignore[attr-defined]
    original = analyze.request

    async def request(verb: str, path: str, **kwargs: Any) -> Any:
        if verb == method and path.endswith(suffix):
            raise GroupDocumentsError("ragger_unavailable", status_code=502)
        return await original(verb, path, **kwargs)

    analyze.request = request


@pytest.mark.parametrize("whole_group", [False, True])
def test_active_analysis_is_discarded_only_after_confirmation(
    tmp_path: Path, whole_group: bool
) -> None:
    client = authed_client(tmp_path, role="user")
    group = _group(client)
    doc = _upload(client, group)
    scope = _scope(group, None if whole_group else doc)
    sid = _start(client, scope)

    refused = _remove(client, group, doc)
    assert (refused.status_code, refused.json()["detail"]) == (409, "analysis_active")
    assert client.get(f"{scope}/sessions/{sid}").json()["state"] != "cancelled"

    sessions = _analyses(client, group, doc)
    assert [(s["scope"], s["shared"]) for s in sessions] == [
        ("group" if whole_group else "document", False)
    ]
    assert _confirm(client, group, doc, sessions).status_code == 204
    assert client.get(f"{scope}/sessions/{sid}").json()["state"] == "cancelled"
    assert _listed(client, group) == []


def test_group_analysis_covering_other_documents_is_flagged_as_shared(tmp_path: Path) -> None:
    client = authed_client(tmp_path, role="user")
    group = _group(client)
    doc = _upload(client, group)
    _upload(client, group)
    _start(client, _scope(group, None))

    assert [s["shared"] for s in _analyses(client, group, doc)] == [True]


@pytest.mark.parametrize("whole_group", [False, True])
def test_published_analysis_is_rolled_back_before_removal(
    tmp_path: Path, whole_group: bool
) -> None:
    client = authed_client(tmp_path, role="user")
    group = _group(client)
    doc = _upload(client, group)
    session = _publish(client, _scope(group, None if whole_group else doc))
    calls = _trash_calls(client)

    assert _remove(client, group, doc).json()["detail"] == "analysis_active"
    assert _confirm(client, group, doc, _analyses(client, group, doc)).status_code == 204
    assert client.get(session).json()["state"] == "rolled_back"
    assert calls == [doc]


def test_group_publication_without_this_document_is_left_alone(tmp_path: Path) -> None:
    client = authed_client(tmp_path, role="user")
    group = _group(client)
    doc = _upload(client, group)
    session = _publish(client, _scope(group, None))
    sid = session.rsplit("/", 1)[-1]
    stored = client.app.state.analyze_reindex.sessions[sid]  # type: ignore[attr-defined]
    stored.view["progress"] = {"covered_docs": ["inny-dokument"], "excluded_docs": []}

    assert _analyses(client, group, doc) == []
    assert _remove(client, group, doc).status_code == 204
    assert client.get(session).json()["state"] == "published"


def test_consent_to_cancel_does_not_cover_a_later_publication(tmp_path: Path) -> None:
    client = authed_client(tmp_path, role="user")
    group = _group(client)
    doc = _upload(client, group)
    session = _publish(client, _scope(group, doc))
    sid = session.rsplit("/", 1)[-1]

    response = client.delete(
        f"/v1/group-documents/{doc}", params={"group_id": group, "discard": f"{sid}:active"}
    )
    assert response.json()["detail"] == "analysis_active"
    assert client.get(session).json()["state"] == "published"
    assert _listed(client, group) == [doc]


@pytest.mark.parametrize("published", [False, True])
def test_failed_analysis_step_keeps_the_document(tmp_path: Path, published: bool) -> None:
    client = authed_client(tmp_path, role="user")
    group = _group(client)
    doc = _upload(client, group)
    scope = _scope(group, doc)
    _publish(client, scope) if published else _start(client, scope)
    sessions = _analyses(client, group, doc)
    calls = _trash_calls(client)
    _fail(client, "POST" if published else "DELETE", "/rollback" if published else "")

    response = _confirm(client, group, doc, sessions)
    assert (response.status_code, response.json()["detail"]) == (502, "analysis_removal_failed")
    assert calls == []
    assert _listed(client, group) == [doc]


def test_failure_after_cancelling_says_what_already_happened(tmp_path: Path) -> None:
    client = authed_client(tmp_path, role="user")
    group = _group(client)
    doc = _upload(client, group)
    _publish(client, _scope(group, None))
    _start(client, _scope(group, doc))
    sessions = _analyses(client, group, doc)
    calls = _trash_calls(client)
    _fail(client, "POST", "/rollback")

    response = _confirm(client, group, doc, sessions)
    assert response.json()["detail"] == "analysis_cancelled_document_kept"
    assert calls == []


@pytest.mark.parametrize(
    ("published", "code"),
    [
        (False, "analysis_cancelled_document_kept"),
        (True, "publication_rolled_back_document_kept"),
    ],
)
def test_failed_trash_after_discarding_says_what_already_happened(
    tmp_path: Path, published: bool, code: str
) -> None:
    client = authed_client(tmp_path, role="user")
    group = _group(client)
    doc = _upload(client, group)
    scope = _scope(group, doc)
    _publish(client, scope) if published else _start(client, scope)
    sessions = _analyses(client, group, doc)

    async def down(_: str) -> None:
        raise GroupDocumentsError("ragger_unavailable", status_code=502)

    client.app.state.group_documents.trash_document = down  # type: ignore[attr-defined]
    response = _confirm(client, group, doc, sessions)
    assert (response.status_code, response.json()["detail"]) == (502, code)
    assert _listed(client, group) == [doc]


def test_member_cannot_see_or_discard_analyses(tmp_path: Path) -> None:
    owner = authed_client(tmp_path, role="user")
    group = _group(owner)
    doc = _upload(owner, group)
    sid = _start(owner, _scope(group, doc))
    member = _second(owner, "kolega")
    assert owner.post(f"/v1/groups/{group}/members", json={"login": "kolega"}).status_code < 300

    assert member.get(f"/v1/group-documents/{doc}/analysis?group_id={group}").status_code == 403
    response = member.delete(
        f"/v1/group-documents/{doc}", params={"group_id": group, "discard": f"{sid}:active"}
    )
    assert response.status_code == 403
    assert owner.get(f"{_scope(group, doc)}/sessions/{sid}").json()["state"] != "cancelled"


@pytest.mark.parametrize(
    ("upstream", "status", "code"),
    [
        (403, 403, "forbidden"),
        (404, 404, "document_not_found"),
        (409, 409, "document_in_trash"),
        (429, 429, "rate_limited"),
        (500, 502, "ragger_unavailable"),
    ],
)
def test_ragger_delete_never_purges_and_maps_errors(upstream: int, status: int, code: str) -> None:
    seen: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, str(request.url)))
        return httpx.Response(200 if len(seen) == 1 else upstream, json={})

    async def run() -> GroupDocumentsError:
        async with httpx.AsyncClient(
            base_url="http://ragger.test", transport=httpx.MockTransport(handler)
        ) as http:
            ragger = HttpRaggerClient(http)
            await ragger.trash_document("abc")
            with pytest.raises(GroupDocumentsError) as failure:
                await ragger.trash_document("abc")
        return failure.value

    error = asyncio.run(run())
    assert seen == [("DELETE", "http://ragger.test/v1/documents/abc")] * 2
    assert (error.status_code, error.code) == (status, code)
