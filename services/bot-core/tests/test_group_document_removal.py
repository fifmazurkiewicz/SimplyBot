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


@pytest.mark.parametrize("whole_group", [False, True])
def test_active_analysis_blocks_removal_until_cancelled(tmp_path: Path, whole_group: bool) -> None:
    client = authed_client(tmp_path, role="user")
    group = _group(client)
    doc = _upload(client, group)
    scope = f"/v1/analyze-reindex/groups/{group}"
    if not whole_group:
        scope += f"/documents/{doc}"
    started = client.post(f"{scope}/sessions", json={"max_cost_usd": 1})
    assert started.status_code == 202, started.text

    response = _remove(client, group, doc)
    assert response.status_code == 409
    assert response.json()["detail"] == "analysis_active"
    assert _listed(client, group) == [doc]

    client.delete(f"{scope}/sessions/{started.json()['session_id']}")
    assert _remove(client, group, doc).status_code == 204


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
