"""D-125: grupy dokumentów użytkowników — własność, członkostwo, wybór w rozmowie, nadużycia."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from bot_core.conversations import ConversationStore
from bot_core.group_documents import FakeGroupDocuments
from bot_core.knowledge import FakeKnowledgeClient, SearchResult
from bot_core.main import create_app
from bot_core.ragger_client import HttpRaggerClient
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

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"
QUESTION = "Ile kosztuje wypłata z bankomatu za granicą?"
BOB, BOB_PASSWORD = "bob", "test-bob-pass-123"  # noqa: S105


class RecordingKnowledge:
    """Zapisuje grupy każdego wyszukiwania; odpowiada jak Fake."""

    def __init__(self) -> None:
        self.groups: list[list[str]] = []
        self._inner = FakeKnowledgeClient()

    async def search(
        self, query: str, *, groups: list[str], top_k: int, trace_id: str
    ) -> SearchResult:
        self.groups.append(list(groups))
        return await self._inner.search(query, groups=groups, top_k=top_k, trace_id=trace_id)


class World:
    def __init__(self, tmp_path: Path, **kwargs: Any) -> None:
        self.knowledge = RecordingKnowledge()
        self.docs = FakeGroupDocuments()
        self.app = create_app(
            settings(tmp_path),
            knowledge_client=self.knowledge,
            group_documents_client=self.docs,
            **kwargs,
        )
        seed_accounts(self.app)
        self.app.state.accounts.create_account(BOB, BOB_PASSWORD, "user")
        self.admin = self._client(ADMIN_LOGIN, ADMIN_PASSWORD)
        self.alice = self._client(USER_LOGIN, USER_PASSWORD)
        self.bob = self._client(BOB, BOB_PASSWORD)

    def _client(self, name: str, password: str) -> TestClient:
        client = TestClient(self.app)
        login(client, name, password)
        return client

    def ids(self, client: TestClient) -> list[str]:
        return [g["group_id"] for g in client.get("/v1/me/groups").json()["groups"]]

    def ask(self, client: TestClient, conversation_id: str) -> None:
        response = client.post(
            f"/v1/conversations/{conversation_id}/turns", json={"text": QUESTION}
        )
        assert response.status_code == 200, response.text


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


def _create(client: TestClient, name: str = "PKO BP") -> dict[str, Any]:
    response = client.post("/v1/groups", json={"name": name})
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


# --- własność i widoczność -------------------------------------------------------------------


def test_user_creates_group_and_becomes_owner_in_ragger_and_registry(world: World) -> None:
    group = _create(world.alice, "PKO BP")
    assert group["group_id"] == "pko-bp"
    assert group["access"] == "owner"
    assert "pko-bp" in world.docs.groups  # utworzona w Raggerze
    assert world.ids(world.alice) == ["simplybot", "pko-bp"]


def test_users_see_only_their_groups_and_admin_sees_all(world: World) -> None:
    _create(world.alice, "pkobp")
    _create(world.bob, "mbank")
    assert world.ids(world.alice) == ["simplybot", "pkobp"]
    assert world.ids(world.bob) == ["simplybot", "mbank"]
    assert set(world.ids(world.admin)) == {"simplybot", "pkobp", "mbank"}


def test_admin_overview_lists_every_group_with_members(world: World) -> None:
    _create(world.alice, "pkobp")
    listing = world.admin.get("/v1/admin/groups").json()["groups"]
    pko = next(g for g in listing if g["group_id"] == "pkobp")
    assert [(m["login"], m["role"]) for m in pko["members"]] == [(USER_LOGIN, "owner")]
    assert world.alice.get("/v1/admin/groups").status_code == 403


def test_duplicate_reserved_and_invalid_names_are_rejected_without_ragger_call(
    world: World,
) -> None:
    _create(world.alice, "pkobp")
    assert world.bob.post("/v1/groups", json={"name": "PKOBP"}).status_code == 409
    assert world.bob.post("/v1/groups", json={"name": "simplybot"}).status_code == 409
    assert world.bob.post("/v1/groups", json={"name": "!!!"}).status_code == 422
    assert set(world.docs.groups) == {"pkobp"}


def test_owner_group_quota_stops_runaway_creation(world: World) -> None:
    for i in range(10):
        _create(world.alice, f"grupa {i}")
    over = world.alice.post("/v1/groups", json={"name": "jedenasta"})
    assert over.status_code == 409
    assert over.json()["detail"] == "group_limit_exceeded"


# --- członkostwo -----------------------------------------------------------------------------


def test_owner_adds_and_removes_member_who_gains_and_loses_access(world: World) -> None:
    _create(world.alice, "pkobp")
    assert "pkobp" not in world.ids(world.bob)
    added = world.alice.post("/v1/groups/pkobp/members", json={"login": BOB})
    assert added.status_code == 201
    assert "pkobp" in world.ids(world.bob)
    bob_id = world.app.state.accounts.get_by_login(BOB).id
    assert world.alice.delete(f"/v1/groups/pkobp/members/{bob_id}").status_code == 204
    assert "pkobp" not in world.ids(world.bob)


def test_member_cannot_add_members_and_outsider_cannot_even_see_the_group(world: World) -> None:
    _create(world.alice, "pkobp")
    world.alice.post("/v1/groups/pkobp/members", json={"login": BOB})
    assert world.bob.post("/v1/groups/pkobp/members", json={"login": "admin"}).status_code == 403
    carol = world.app.state.accounts.create_account("carol", "test-carol-pass-1", "user")
    outsider = world._client(carol.login, "test-carol-pass-1")
    assert outsider.post("/v1/groups/pkobp/members", json={"login": BOB}).status_code == 404
    assert outsider.get("/v1/groups/pkobp/members").status_code == 404


def test_admin_can_manage_any_group_and_owner_cannot_be_removed(world: World) -> None:
    _create(world.alice, "pkobp")
    assert world.admin.post("/v1/groups/pkobp/members", json={"login": BOB}).status_code == 201
    alice_id = world.app.state.accounts.get_by_login(USER_LOGIN).id
    response = world.admin.delete(f"/v1/groups/pkobp/members/{alice_id}")
    assert response.status_code == 409
    assert response.json()["detail"] == "owner_not_removable"


def test_unknown_login_is_404(world: World) -> None:
    _create(world.alice, "pkobp")
    response = world.alice.post("/v1/groups/pkobp/members", json={"login": "nobody"})
    assert response.status_code == 404


# --- usuwanie --------------------------------------------------------------------------------


def test_admin_delete_requires_confirmation_then_cascades_to_ragger(world: World) -> None:
    _create(world.alice, "pkobp")
    upload = world.alice.post(
        "/v1/group-documents?group_id=pkobp", files={"file": ("a.pdf", PDF, "application/pdf")}
    )
    assert upload.status_code == 202

    assert world.admin.delete("/v1/admin/groups/pkobp").status_code == 422
    assert "pkobp" in world.docs.groups  # bez potwierdzenia nic nie znika

    assert world.admin.delete("/v1/admin/groups/pkobp?confirm=pkobp").status_code == 204
    assert "pkobp" not in world.docs.groups
    assert world.docs._items == []  # dokumenty skasowane w Raggerze
    assert "pkobp" not in world.ids(world.admin)
    assert "pkobp" not in world.ids(world.alice)


def test_only_admin_deletes_and_base_group_is_protected(world: World) -> None:
    _create(world.alice, "pkobp")
    assert world.alice.delete("/v1/admin/groups/pkobp?confirm=pkobp").status_code == 403
    protected = world.admin.delete("/v1/admin/groups/simplybot?confirm=simplybot")
    assert protected.status_code == 409


def test_ragger_failure_keeps_registry_so_delete_can_be_retried(world: World) -> None:
    _create(world.alice, "pkobp")

    async def boom(group_id: str) -> None:
        raise RuntimeError("ragger down")

    world.docs.delete_group = boom  # type: ignore[method-assign]
    with pytest.raises(RuntimeError):
        world.admin.delete("/v1/admin/groups/pkobp?confirm=pkobp")
    assert "pkobp" in world.ids(world.admin)


# --- rozmowa: wybór grupy, walidacja dostępu, nadużycia ---------------------------------------


def test_conversation_defaults_to_account_default_then_searches_only_that_group(
    world: World,
) -> None:
    _create(world.alice, "pkobp")
    assert world.alice.put("/v1/me/groups/default", json={"group_id": "pkobp"}).status_code == 204
    created = world.alice.post("/v1/conversations", json={"channel": "text"}).json()
    assert created["doc_group"] == "pkobp"
    world.ask(world.alice, created["conversation_id"])
    assert world.knowledge.groups and all(g == ["pkobp"] for g in world.knowledge.groups)


def test_base_group_is_default_and_searched_as_before(world: World) -> None:
    created = world.alice.post("/v1/conversations", json={"channel": "text"}).json()
    assert created["doc_group"] == "simplybot"
    world.ask(world.alice, created["conversation_id"])
    assert all(g == ["simplybot"] for g in world.knowledge.groups)


def test_abuse_user_cannot_start_conversation_in_foreign_group_by_typing_its_name(
    world: World,
) -> None:
    _create(world.alice, "pkobp")
    attempt = world.bob.post("/v1/conversations", json={"channel": "text", "doc_group": "pkobp"})
    assert attempt.status_code == 404
    ghost = world.bob.post("/v1/conversations", json={"channel": "text", "doc_group": "nie-ma"})
    assert ghost.status_code == 404  # brak vs cudza: nieodróżnialne
    assert world.knowledge.groups == []


def test_abuse_user_cannot_switch_running_conversation_to_foreign_group(world: World) -> None:
    _create(world.alice, "pkobp")
    cid = world.bob.post("/v1/conversations", json={"channel": "text"}).json()["conversation_id"]
    switch = world.bob.put(f"/v1/conversations/{cid}/doc-group", json={"doc_group": "pkobp"})
    assert switch.status_code == 404
    world.ask(world.bob, cid)
    assert all(g == ["simplybot"] for g in world.knowledge.groups)


def test_abuse_default_cannot_be_pointed_at_foreign_group(world: World) -> None:
    _create(world.alice, "pkobp")
    response = world.bob.put("/v1/me/groups/default", json={"group_id": "pkobp"})
    assert response.status_code == 404


def test_member_switches_group_mid_conversation_and_next_search_uses_it(world: World) -> None:
    _create(world.alice, "pkobp")
    world.alice.post("/v1/groups/pkobp/members", json={"login": BOB})
    cid = world.bob.post("/v1/conversations", json={"channel": "text"}).json()["conversation_id"]
    world.ask(world.bob, cid)
    switched = world.bob.put(f"/v1/conversations/{cid}/doc-group", json={"doc_group": "pkobp"})
    assert switched.status_code == 200
    world.ask(world.bob, cid)
    assert world.knowledge.groups[0] == ["simplybot"]
    assert world.knowledge.groups[-1] == ["pkobp"]


def test_abuse_removed_member_cannot_keep_searching_in_open_conversation(world: World) -> None:
    _create(world.alice, "pkobp")
    world.alice.post("/v1/groups/pkobp/members", json={"login": BOB})
    cid = world.bob.post(
        "/v1/conversations", json={"channel": "text", "doc_group": "pkobp"}
    ).json()["conversation_id"]
    bob_id = world.app.state.accounts.get_by_login(BOB).id
    world.alice.delete(f"/v1/groups/pkobp/members/{bob_id}")
    world.ask(world.bob, cid)
    assert world.knowledge.groups == [["simplybot"]]  # nigdy ["pkobp"]


def test_doc_group_is_persisted_and_visible_to_admin(world: World, tmp_path: Path) -> None:
    _create(world.alice, "pkobp")
    cid = world.alice.post(
        "/v1/conversations", json={"channel": "text", "doc_group": "pkobp"}
    ).json()["conversation_id"]
    world.ask(world.alice, cid)

    listed = world.admin.get("/v1/admin/conversations").json()["conversations"]
    assert listed[0]["doc_group"] == "pkobp"

    path = tmp_path / "conversations.sqlite"
    world.app.state.store.close()
    reloaded = ConversationStore(str(path))
    assert reloaded.get(cid) is not None
    assert reloaded.get(cid).doc_group == "pkobp"  # type: ignore[union-attr]


def test_debug_trace_records_the_searched_group(world: World) -> None:
    _create(world.alice, "pkobp")
    cid = world.alice.post(
        "/v1/conversations", json={"channel": "text", "doc_group": "pkobp"}
    ).json()["conversation_id"]
    world.ask(world.alice, cid)
    debug = world.admin.get(f"/v1/admin/conversations/{cid}/debug").json()
    ragger = next(t["debug"]["ragger"] for t in debug["turns"] if t.get("debug"))
    assert ragger["request"]["groups"] == ["pkobp"]


# --- dokumenty grupy -------------------------------------------------------------------------


def test_documents_list_and_upload_follow_selected_group_and_roles(world: World) -> None:
    _create(world.alice, "pkobp")
    world.alice.post("/v1/groups/pkobp/members", json={"login": BOB})
    files = {"file": ("a.pdf", PDF, "application/pdf")}
    assert world.alice.post("/v1/group-documents?group_id=pkobp", files=files).status_code == 202
    listing = world.bob.get("/v1/group-documents?group_id=pkobp").json()
    assert [d["filename"] for d in listing["documents"]] == ["a.pdf"]
    assert listing["group_id"] == "pkobp"
    # członek czyta, ale nie wgrywa
    assert world.bob.post("/v1/group-documents?group_id=pkobp", files=files).status_code == 403
    # grupa bazowa nadal tylko dla admina i bez cudzych dokumentów
    assert world.admin.get("/v1/group-documents").json()["documents"] == []
    assert world.alice.get("/v1/group-documents").status_code == 403


def test_abuse_documents_of_foreign_group_are_invisible(world: World) -> None:
    _create(world.alice, "pkobp")
    assert world.bob.get("/v1/group-documents?group_id=pkobp").status_code == 404
    files = {"file": ("a.pdf", PDF, "application/pdf")}
    assert world.bob.post("/v1/group-documents?group_id=pkobp", files=files).status_code == 404


def test_requires_login(world: World) -> None:
    anon = TestClient(world.app)
    for method, path in [
        ("get", "/v1/me/groups"),
        ("post", "/v1/groups"),
        ("get", "/v1/admin/groups"),
    ]:
        assert getattr(anon, method)(path).status_code == 401


# --- klient HTTP Raggera (kontrakt PR #274) ---------------------------------------------------


def _ragger(handler: Any) -> HttpRaggerClient:
    http = httpx.AsyncClient(base_url="https://ragger.test", transport=httpx.MockTransport(handler))
    return HttpRaggerClient(http, timeout_s=2.0)


@pytest.mark.anyio
async def test_ragger_client_create_and_delete_group_follow_contract() -> None:
    seen: list[tuple[str, str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else None
        seen.append((request.method, request.url.path, body))
        if request.method == "POST":
            return httpx.Response(
                201, json={"group_id": "pkobp", "name": "PKO BP", "created_at": "t"}
            )
        return httpx.Response(204)

    client = _ragger(handler)
    await client.create_group(slug="pkobp", name="PKO BP")
    await client.delete_group("pkobp")
    assert seen == [
        ("POST", "/v1/groups", {"slug": "pkobp", "name": "PKO BP"}),
        ("DELETE", "/v1/groups/pkobp", None),
    ]


@pytest.mark.anyio
async def test_ragger_client_maps_group_errors() -> None:
    from bot_core.group_documents import GroupDocumentsError

    def conflict(code: str) -> Any:
        return lambda _r: httpx.Response(409, json={"error": {"code": code}})

    with pytest.raises(GroupDocumentsError) as exc:
        await _ragger(conflict("group_limit_exceeded")).create_group(slug="x", name="x")
    assert exc.value.code == "group_limit_exceeded"
    with pytest.raises(GroupDocumentsError) as exc:
        await _ragger(conflict("group_exists")).create_group(slug="x", name="x")
    assert exc.value.code == "group_exists"
    with pytest.raises(GroupDocumentsError) as exc:
        await _ragger(lambda _r: httpx.Response(403)).create_group(slug="x", name="x")
    assert exc.value.code == "forbidden"
    # grupa już nie istnieje w Raggerze → usunięcie lokalne wolno dokończyć
    await _ragger(lambda _r: httpx.Response(404)).delete_group("x")


@pytest.mark.anyio
async def test_search_sends_selected_group_ids_to_ragger() -> None:
    bodies: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(500)

    await _ragger(handler).search("opłata", groups=["pkobp"], top_k=3, trace_id="t")
    assert bodies[0]["scope"] == {"group_ids": ["pkobp"]}


@pytest.mark.anyio
async def test_upload_targets_selected_group() -> None:
    targets: list[bytes] = []

    def handler(request: httpx.Request) -> httpx.Response:
        targets.append(request.content)
        return httpx.Response(500)

    from bot_core.group_documents import GroupDocumentsError

    with pytest.raises(GroupDocumentsError):
        await _ragger(handler).upload(
            filename="a.pdf", content=PDF, content_type="application/pdf", group_id="pkobp"
        )
    assert b"group:pkobp" in targets[0]
