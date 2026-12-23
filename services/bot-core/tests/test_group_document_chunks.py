"""Podgląd fragmentów dokumentu grupy: ACL proxy (D-125) i mapowanie błędów Raggera."""

from __future__ import annotations

import uuid
from pathlib import Path

import httpx
import pytest
from bot_core.group_documents import DocumentChunk, GroupDocumentsError
from bot_core.ragger_client import HttpRaggerClient

from .test_doc_groups import BOB, PDF, World, _create


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


def _upload(world: World, group_id: str, *, indexed: bool = True) -> str:
    response = world.alice.post(
        f"/v1/group-documents?group_id={group_id}",
        files={"file": ("regulamin.pdf", PDF, "application/pdf")},
    )
    assert response.status_code == 202, response.text
    item = response.json()["documents"][0]
    if indexed:
        world.alice.get(f"/v1/group-documents/jobs/{item['job_id']}?group_id={group_id}")
    return str(item["doc_id"])


def _url(doc_id: str, group_id: str, extra: str = "") -> str:
    return f"/v1/group-documents/{doc_id}/chunks?group_id={group_id}{extra}"


def test_owner_member_and_admin_read_chunks_page_by_page(world: World) -> None:
    group = _create(world.alice)["group_id"]
    world.alice.post(f"/v1/groups/{group}/members", json={"login": BOB})
    doc_id = _upload(world, group)
    world.docs.chunks[doc_id] = [
        DocumentChunk(f"c{n}", f"fragment {n}", page=n, section="Opłaty", kind="table")
        for n in (1, 2, 3)
    ]

    for client in (world.alice, world.bob, world.admin):
        response = client.get(_url(doc_id, group, "&limit=2"))
        assert response.status_code == 200, response.text
        body = response.json()
        assert [c["text"] for c in body["items"]] == ["fragment 1", "fragment 2"]
        assert body["next_offset"] == 2

    last = world.bob.get(_url(doc_id, group, "&limit=2&offset=2")).json()
    assert [c["text"] for c in last["items"]] == ["fragment 3"]
    assert last["next_offset"] is None
    assert set(last["items"][0]) == {"chunk_id", "text", "kind", "page", "page_end", "section"}


def test_stranger_gets_404_and_cannot_reach_foreign_doc_through_own_group(world: World) -> None:
    secret = _create(world.alice, "Tajne")["group_id"]
    doc_id = _upload(world, secret)
    own = _create(world.bob, "Boba")["group_id"]

    assert world.bob.get(_url(doc_id, secret)).status_code == 404
    via_own = world.bob.get(_url(doc_id, own))
    assert via_own.status_code == 404
    assert via_own.json()["detail"] == "document_not_found"


def test_removed_member_loses_preview(world: World) -> None:
    group = _create(world.alice)["group_id"]
    members = world.alice.post(f"/v1/groups/{group}/members", json={"login": BOB}).json()
    doc_id = _upload(world, group)
    bob_id = next(m["account_id"] for m in members["members"] if m["login"] == BOB)
    world.alice.delete(f"/v1/groups/{group}/members/{bob_id}")

    assert world.bob.get(_url(doc_id, group)).status_code == 404


def test_base_group_is_admin_only(world: World) -> None:
    response = world.bob.get(_url(str(uuid.uuid4()), "simplybot"))
    assert response.status_code == 403


def test_document_still_indexing_returns_409(world: World) -> None:
    group = _create(world.alice)["group_id"]
    doc_id = _upload(world, group, indexed=False)

    response = world.alice.get(_url(doc_id, group))
    assert response.status_code == 409
    assert response.json()["detail"] == "document_not_ready"


@pytest.mark.parametrize("query", ["&limit=201", "&limit=0", "&offset=-1"])
def test_pagination_bounds_are_validated(world: World, query: str) -> None:
    group = _create(world.alice)["group_id"]
    assert world.alice.get(_url(str(uuid.uuid4()), group, query)).status_code == 422


def test_unauthenticated_and_non_uuid_ids_are_rejected(world: World) -> None:
    from fastapi.testclient import TestClient

    anonymous = TestClient(world.app)
    assert anonymous.get(_url(str(uuid.uuid4()), "simplybot")).status_code == 401
    assert world.admin.get(_url("..%2F..%2Fgroups", "simplybot")).status_code in (404, 422)


def _client(status: int, body: object) -> HttpRaggerClient:
    transport = httpx.MockTransport(lambda _: httpx.Response(status, json=body))
    return HttpRaggerClient(httpx.AsyncClient(transport=transport, base_url="http://ragger"))


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("status", "error", "expected_status", "code"),
    [
        (404, "not_found", 404, "document_not_found"),
        (409, "document_not_ready", 409, "document_not_ready"),
        (409, "document_in_trash", 409, "document_in_trash"),
        (503, "index_unavailable", 503, "index_unavailable"),
        (500, "boom", 502, "ragger_unavailable"),
        (401, "unauthorized", 403, "forbidden"),
    ],
)
async def test_ragger_errors_are_mapped(
    status: int, error: str, expected_status: int, code: str
) -> None:
    client = _client(status, {"error": error, "detail": "x"})
    with pytest.raises(GroupDocumentsError) as caught:
        await client.document_chunks(str(uuid.uuid4()), offset=0, limit=20)
    assert (caught.value.status_code, caught.value.code) == (expected_status, code)


@pytest.mark.anyio
async def test_ragger_chunks_drop_internal_fields_and_forward_pagination() -> None:
    seen: list[httpx.URL] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url)
        row = {
            "chunk_id": "c1",
            "text": "tekst",
            "kind": "text",
            "page": 4,
            "page_end": 5,
            "section": None,
            "owner_id": "secret-owner",
            "group_ids": ["other-group"],
        }
        return httpx.Response(200, json={"items": [row], "next_offset": 40})

    client = HttpRaggerClient(
        httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://ragger")
    )
    page = await client.document_chunks("d1", offset=20, limit=20)

    assert seen[0].path == "/v1/documents/d1/chunks"
    assert dict(seen[0].params) == {"offset": "20", "limit": "20"}
    assert page.next_offset == 40
    assert page.items == [DocumentChunk("c1", "tekst", page=4, page_end=5)]


# --- D-139: job i lista nie przeciekają między grupami ---------------------------------


def _job_url(job_id: str, group_id: str) -> str:
    return f"/v1/group-documents/jobs/{job_id}?group_id={group_id}"


def _job_of(world: World, doc_id: str) -> str:
    return next(j for j, v in world.docs._jobs.items() if v.doc_id == doc_id)


def test_job_of_foreign_group_is_404_but_own_job_is_200(world: World) -> None:
    group_a = _create(world.alice, "A")["group_id"]
    group_b = _create(world.bob, "B")["group_id"]
    doc_b = _upload_as(world.bob, group_b)
    doc_a = _upload(world, group_a)

    foreign = world.alice.get(_job_url(_job_of(world, doc_b), group_a))
    assert foreign.status_code == 404
    assert foreign.json()["detail"] == "job_not_found"
    assert world.alice.get(_job_url(_job_of(world, doc_a), group_a)).status_code == 200


def test_admin_still_needs_job_to_match_requested_group(world: World) -> None:
    group_a = _create(world.alice, "A")["group_id"]
    group_b = _create(world.bob, "B")["group_id"]
    doc_b = _upload_as(world.bob, group_b)
    job_b = _job_of(world, doc_b)

    assert world.admin.get(_job_url(job_b, group_b)).status_code == 200
    assert world.admin.get(_job_url(job_b, group_a)).status_code == 404


def test_job_with_unknown_document_is_404(world: World) -> None:
    group = _create(world.alice)["group_id"]
    from bot_core.group_documents import GroupDocumentJob

    world.docs._jobs["orphan"] = GroupDocumentJob("orphan", "", "queued")
    world.docs._jobs["ghost"] = GroupDocumentJob("ghost", str(uuid.uuid4()), "queued")
    assert world.alice.get(_job_url("orphan", group)).status_code == 404
    assert world.alice.get(_job_url("ghost", group)).status_code == 404


def _upload_as(client: object, group_id: str) -> str:
    response = client.post(  # type: ignore[attr-defined]
        f"/v1/group-documents?group_id={group_id}",
        files={"file": ("b.pdf", PDF, "application/pdf")},
    )
    assert response.status_code == 202, response.text
    return str(response.json()["documents"][0]["doc_id"])


@pytest.mark.anyio
async def test_listing_hides_documents_without_group_or_in_other_groups() -> None:
    def row(doc_id: str, groups: list[str] | None) -> dict[str, object]:
        return {"document": {"doc_id": doc_id, "filename": f"{doc_id}.pdf", "group_ids": groups}}

    rows = [row("mine", ["g1"]), row("other", ["g2"]), row("empty", []), row("none", None)]

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"items": rows})

    client = HttpRaggerClient(
        httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://ragger")
    )
    assert [i.doc_id for i in await client.list_documents("g1")] == ["mine"]
