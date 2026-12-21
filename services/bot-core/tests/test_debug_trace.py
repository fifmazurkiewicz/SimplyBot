"""D-105: ślad Debug — zapis, autoryzacja admin, maskowanie sekretów."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from bot_core.classifier import Classification, StubClassifier
from bot_core.debug_trace import TurnDebugCollector, dialog_state_snapshot, mask_secrets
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


def test_mask_secrets_redacts_api_keys_and_pii() -> None:
    payload = mask_secrets(
        {
            "Authorization": "Bearer sk-live-secret",
            "X-API-Key": "ragger-key",
            "nested": {"token": "abc", "query": "pesel 44051401359"},
            "safe": "opłata za kartę",
        }
    )
    assert payload["Authorization"] == "***"
    assert payload["X-API-Key"] == "***"
    assert payload["nested"]["token"] == "***"
    assert "[pesel]" in payload["nested"]["query"]
    assert payload["safe"] == "opłata za kartę"


def test_dialog_state_snapshot_reads_pending_without_mutating() -> None:
    from bot_core.conversations import Conversation, PendingClarification

    conversation = Conversation(
        conversation_id="c1",
        channel="text",
        persona_id="p1",
        profile_id="prof",
        owner_account_id="a1",
        product_id="konto_plus",
    )
    conversation.pending_clarification = PendingClarification(
        question="Która karta?",
        bot_text="Doprecyzuj kartę.",
    )
    snap = dialog_state_snapshot(conversation)
    assert snap["product_id"] == "konto_plus"
    assert snap["pending_clarification"]["question"] == "Która karta?"
    assert conversation.pending_clarification is not None
    assert conversation.pending_clarification.question == "Która karta?"


def test_debug_endpoint_requires_admin(tmp_path: Path) -> None:
    admin, user = _clients(tmp_path)
    created = user.post("/v1/conversations", json={"channel": "text"})
    cid = created.json()["conversation_id"]
    assert user.get(f"/v1/admin/conversations/{cid}/debug").status_code == 403
    assert admin.get(f"/v1/admin/conversations/{cid}/debug").status_code == 200


def test_debug_trace_stored_after_turn_and_masks_secrets(tmp_path: Path) -> None:
    admin, user = _clients(tmp_path)
    cid = user.post("/v1/conversations", json={"channel": "text"}).json()["conversation_id"]
    turn = user.post(
        f"/v1/conversations/{cid}/turns",
        json={"text": "Ile kosztuje wypłata z bankomatu za granicą?"},
    )
    assert turn.status_code == 200
    assert _parse_sse(turn.text)[-1][0] == "final"

    body = admin.get(f"/v1/admin/conversations/{cid}/debug").json()
    assert body["conversation_id"] == cid
    assert body["turns"], "oczekiwano co najmniej jednej tury ze śladem"
    row = body["turns"][0]
    assert row["index"] == 0
    assert "bankomatu" in row["user_text"]
    debug = row["debug"]
    assert isinstance(debug, dict)
    assert debug["prompts"]
    assert any(p["kind"] == "classifier" for p in debug["prompts"])
    assert debug["classifier"]["output"]["intent"]
    assert "confidence" in debug["classifier"]["output"]
    assert debug["dialog_state"]["channel"] == "text"
    assert debug["outcome"]["reason"]
    assert debug["turn_total_ms"] is not None

    # Abuse: wstrzyknięty sekret w collectorze nie może wyciec przez API.
    collector = TurnDebugCollector(user_text="x", dialog_state={})
    collector.ragger = {
        "request": {"headers": {"Authorization": "Bearer sk-secret", "X-API-Key": "key"}},
        "response": {"raw": {"api_key": "should-hide"}},
    }
    masked = collector.as_dict()
    assert masked["ragger"]["request"]["headers"]["Authorization"] == "***"
    assert masked["ragger"]["request"]["headers"]["X-API-Key"] == "***"
    assert masked["ragger"]["response"]["raw"]["api_key"] == "***"


def test_debug_404_unknown_conversation(tmp_path: Path) -> None:
    admin, _user = _clients(tmp_path)
    assert admin.get("/v1/admin/conversations/missing/debug").status_code == 404


def test_debug_next_turn_sees_pending_clarification_from_dialog(tmp_path: Path) -> None:
    """Po dopytaniu (#211) kolejna tura w Debug ma pending w dialog_state."""
    import asyncio

    from bot_core.conversations import Conversation
    from bot_core.escalation import EscalationStore
    from bot_core.knowledge import Hit, SearchResult
    from bot_core.responder import Reply
    from bot_core.turns import TurnDeps, run_turn

    class ClarifyClassifier:
        def classify(self, text: str) -> Classification:
            return Classification(
                intent="fees_question",
                route="knowledge",
                search_query=text,
                confidence=0.95,
            )

    class Knowledge:
        async def search(
            self, query: str, *, groups: list[str], top_k: int, trace_id: str
        ) -> SearchResult:
            return SearchResult(status="ok", hits=[Hit("t", "Taryfa", "3 procent.", "§1", 1.0)])

    class Answerer:
        def answer(self, result: SearchResult, question: str, **_: object) -> Reply:
            return Reply(
                sentences=["O jaką kartę chodzi?"],
                knowledge_answer={"sentences": [], "sources": [], "needs_clarification": True},
            )

    conv = Conversation("c1", "text", "persona", None, owner_account_id="owner")
    deps = TurnDeps(
        settings=settings(tmp_path),
        classifier=ClarifyClassifier(),
        knowledge=Knowledge(),
        escalation_store=EscalationStore(),
        answerer=Answerer(),  # type: ignore[arg-type]
    )

    async def first() -> None:
        async for _ in run_turn(conv, "ile kosztuje wypłata", deps):
            pass

    asyncio.run(first())
    assert conv.pending_clarification is not None
    assert conv.turns and conv.turns[-1].debug_trace is not None

    async def second() -> None:
        async for _ in run_turn(conv, "debetowa", deps):
            pass

    asyncio.run(second())
    debug = conv.turns[-1].debug_trace
    assert debug is not None
    pending = debug["dialog_state"]["pending_clarification"]
    assert pending is not None
    assert "kartę" in pending["bot_text"]


def test_debug_includes_ragger_section_on_knowledge_turn(tmp_path: Path) -> None:
    class KnowledgeClassifier:
        def classify(self, text: str) -> Classification:
            return Classification(
                intent="login_problem",
                route="knowledge",
                search_query="nie moge sie zalogowac do aplikacji",
                confidence=0.95,
            )

    app = create_app(settings(tmp_path), classifier=KnowledgeClassifier())
    seed_accounts(app)
    admin = TestClient(app)
    login(admin, ADMIN_LOGIN, ADMIN_PASSWORD)
    user = TestClient(app)
    login(user, USER_LOGIN, USER_PASSWORD)
    cid = user.post("/v1/conversations", json={"channel": "text"}).json()["conversation_id"]
    assert (
        user.post(
            f"/v1/conversations/{cid}/turns",
            json={"text": "Nie mogę się zalogować do aplikacji."},
        ).status_code
        == 200
    )
    debug = admin.get(f"/v1/admin/conversations/{cid}/debug").json()["turns"][0]["debug"]
    assert debug["ragger"] is not None
    assert debug["ragger"]["request"]["endpoint"] == "/v1/search"
    assert debug["ragger"]["request"]["groups"] == ["simplybot"]
    assert debug["ragger"]["request"]["headers"]["Authorization"] == "***"
    assert debug["ragger"]["response"]["status"] in {"ok", "no_evidence", "unavailable"}


def _stages(raw: dict[str, Any]) -> dict[str, Any]:
    collector = TurnDebugCollector(user_text="x", dialog_state={})
    collector.set_ragger_response(raw=raw, hits=[], status="ok", latency_ms=5)
    response: dict[str, Any] = collector.as_dict()["ragger"]["response"]
    return response


def test_debug_stages_prefer_gemini_decisions_and_hide_drex_alias() -> None:
    raw = {"timings_ms": {"gemini_decisions": 388, "drex": 388, "total": 790}}
    response = _stages({**raw, "gemini_decisions_rejected": [{"chunk_id": "c1"}]})
    assert response["stages"]["timings_ms"] == {"gemini_decisions": 388, "total": 790}
    assert response["stages"]["decision_rejected"] == [{"chunk_id": "c1"}]
    assert "drex" not in response["raw"]["timings_ms"]


def test_debug_stages_fall_back_to_legacy_drex_fields() -> None:
    response = _stages({"timings_ms": {"drex": 120}, "trace": {"drex_rejected": ["c2"]}})
    assert response["stages"]["timings_ms"] == {"gemini_decisions": 120}
    assert response["stages"]["decision_rejected"] == ["c2"]


def test_debug_stages_tolerate_missing_timings() -> None:
    response = _stages({"trace_id": "t"})
    assert response["stages"] == {"timings_ms": {}, "decision_rejected": None}
