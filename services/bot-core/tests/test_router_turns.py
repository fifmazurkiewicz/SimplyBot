"""Router tury CORE-05: knowledge / action→flow / escalation; aktywny flow wygrywa."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from bot_core.bank_client import FakeBankClient, PromptSafeResult
from bot_core.classifier import Classification, StubClassifier
from bot_core.config import Settings
from bot_core.knowledge import FakeKnowledgeClient, SearchResult
from bot_core.main import create_app
from fastapi.testclient import TestClient

from .auth_helpers import authed_client, seed_accounts
from .auth_helpers import settings as auth_settings

FAST = {"filler_after_s": 0.05, "timeout_knowledge_s": 0.2, "timeout_first_sentence_s": 1.0}


def settings(**overrides: Any) -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        knowledge_client="fake",
        classifier_backend="stub",
        **{**FAST, **overrides},
    )


def client_app(tmp_path: Path, **kwargs: Any) -> TestClient:
    return authed_client(tmp_path, app_settings=auth_settings(tmp_path), **kwargs)


def authed_from_app(tmp_path: Path, app: Any) -> TestClient:
    from .auth_helpers import ADMIN_LOGIN, ADMIN_PASSWORD, login

    _ = tmp_path
    seed_accounts(app)
    client = TestClient(app)
    login(client, ADMIN_LOGIN, ADMIN_PASSWORD)
    return client


def parse_sse(body: str) -> list[tuple[str, Any]]:
    events = []
    for block in body.strip().split("\n\n"):
        name, data = "message", None
        for line in block.splitlines():
            if line.startswith("event:"):
                name = line.removeprefix("event:").strip()
            elif line.startswith("data:"):
                data = json.loads(line.removeprefix("data:").strip())
        events.append((name, data))
    return events


def start(client: TestClient) -> str:
    response = client.post("/v1/conversations", json={"channel": "text"})
    assert response.status_code == 201
    conversation_id: str = response.json()["conversation_id"]
    return conversation_id


def say(client: TestClient, conversation_id: str, text: str) -> list[tuple[str, Any]]:
    response = client.post(f"/v1/conversations/{conversation_id}/turns", json={"text": text})
    assert response.status_code == 200
    return parse_sse(response.text)


def spoken(events: list[tuple[str, Any]]) -> str:
    return " ".join(data["text"] for name, data in events if name == "sentence")


class RecordingKnowledge:
    """Zapisuje zapytania; opcjonalnie deleguje do FakeKnowledgeClient (cytaty)."""

    def __init__(self, *, delegate: bool = False) -> None:
        self.queries: list[str] = []
        self._inner = FakeKnowledgeClient() if delegate else None

    async def search(
        self, query: str, *, groups: list[str], top_k: int, trace_id: str
    ) -> SearchResult:
        self.queries.append(query)
        if self._inner is not None:
            return await self._inner.search(query, groups=groups, top_k=top_k, trace_id=trace_id)
        return SearchResult(status="no_evidence", hits=[])


class ScriptedClassifier:
    """Double: mapuje frazy na Classification (Stub nie zwraca action/escalation)."""

    def __init__(
        self, rules: list[tuple[str, Classification]], default: Classification | None = None
    ) -> None:
        self._rules = [(needle.lower(), c) for needle, c in rules]
        self._default = default or Classification(
            intent="unclassified", route="knowledge", search_query="fallback"
        )
        self._meta = StubClassifier()

    def classify(self, text: str) -> Classification:
        lowered = text.lower()
        for needle, classification in self._rules:
            if needle in lowered:
                return classification
        meta = self._meta.classify(text)
        if meta.route == "meta":
            return meta
        return replace(self._default, search_query=text.strip())


class RecordingBank:
    """U-1: loguje fazy call_tool — asercja braku commit przy porzuceniu flow."""

    def __init__(self, inner: FakeBankClient | None = None) -> None:
        self._inner = inner or FakeBankClient()
        self.phases: list[str | None] = []

    async def call_tool(
        self,
        name: str,
        *,
        conversation_id: str,
        persona_id: str,
        body: dict[str, Any] | None = None,
        phase: str | None = None,
    ) -> PromptSafeResult:
        self.phases.append(phase)
        return await self._inner.call_tool(
            name,
            conversation_id=conversation_id,
            persona_id=persona_id,
            body=body,
            phase=phase,
        )

    async def get_confirmation(
        self,
        confirmation_id: str,
        *,
        conversation_id: str,
        persona_id: str,
    ) -> PromptSafeResult:
        return await self._inner.get_confirmation(
            confirmation_id,
            conversation_id=conversation_id,
            persona_id=persona_id,
        )


def _app_with_classifier(
    tmp_path: Path,
    classifier: Any,
    *,
    knowledge: Any | None = None,
    bank: Any | None = None,
) -> Any:
    app = create_app(auth_settings(tmp_path), knowledge_client=knowledge, bank_client=bank)
    seed_accounts(app)
    app.state.turn_deps = replace(app.state.turn_deps, classifier=classifier)
    return app


def _action_classifier() -> ScriptedClassifier:
    return ScriptedClassifier(
        [
            (
                "zgubiłem kartę",
                Classification(intent="card_lost_stolen", route="action"),
            ),
        ]
    )


def test_knowledge_route_answers_with_citation_from_fake_client(tmp_path: Path) -> None:
    """R-05: trasa knowledge → cytat z FakeKnowledgeClient."""
    client = client_app(tmp_path)
    conversation_id = start(client)

    events = say(client, conversation_id, "Ile kosztuje wypłata z bankomatu za granicą?")

    answer = spoken(events)
    assert "3 procent" in answer
    assert "Źródło:" in answer
    final = events[-1][1]
    assert final["route"] == "knowledge"
    assert final["citations"]
    assert final["escalation_reason"] is None
    assert isinstance(final.get("ragger_response"), dict)
    assert final["ragger_response"].get("client") == "fake"
    assert final["ragger_response"].get("results")


def test_action_route_runs_full_block_card_flow_via_turns(tmp_path: Path) -> None:
    """IND-REV-02: route=action → start_flow; zgoda → commit (FakeBankClient)."""
    classifier = ScriptedClassifier(
        [
            (
                "zgubiłem kartę",
                Classification(intent="card_lost_stolen", route="action"),
            ),
        ]
    )
    app = _app_with_classifier(tmp_path, classifier)
    client = authed_from_app(tmp_path, app)

    created = client.post("/v1/conversations", json={"channel": "text", "persona_id": "pers_marek"})
    assert created.status_code == 201
    conversation_id = created.json()["conversation_id"]

    start_events = say(client, conversation_id, "Zgubiłem kartę")
    assert start_events[-1][1]["route"] == "action"
    assert start_events[-1][1]["intent"] == "card_lost_stolen"
    assert "0012" in spoken(start_events)
    assert "Czy mam to zrobić" in spoken(start_events)

    done_events = say(client, conversation_id, "tak")
    assert done_events[-1][1]["route"] == "action"
    spoken_done = spoken(done_events).lower()
    assert "0012" in spoken_done
    assert "zastrzeż" in spoken_done or "zastrzeg" in spoken_done


def test_escalation_route_ends_safely_without_knowledge_search(tmp_path: Path) -> None:
    """D-84: escalation → bezpieczna odpowiedź, koniec, bez Raggera."""
    knowledge = RecordingKnowledge()
    classifier = ScriptedClassifier(
        [
            (
                "konsultant",
                Classification(intent="human_agent", route="escalation"),
            ),
        ]
    )
    app = _app_with_classifier(tmp_path, classifier, knowledge=knowledge)
    client = authed_from_app(tmp_path, app)
    conversation_id = start(client)

    events = say(client, conversation_id, "Połącz mnie z konsultantem")

    answer = spoken(events).lower()
    assert "konsultant" in answer
    final = events[-1][1]
    assert final["route"] == "escalation"
    assert final["intent"] == "human_agent"
    assert final["end_conversation"] is True
    assert final["escalation_reason"] == "human_agent"
    assert final["citations"] == []
    assert knowledge.queries == []

    after = client.post(f"/v1/conversations/{conversation_id}/turns", json={"text": "Halo?"})
    assert after.status_code == 409


def test_active_flow_wins_over_new_knowledge_intent(tmp_path: Path) -> None:
    """Aktywny flow ma pierwszeństwo: pytanie o opłaty nie woła KnowledgeClient."""
    knowledge = RecordingKnowledge()
    classifier = ScriptedClassifier(
        [
            (
                "zgubiłem kartę",
                Classification(intent="card_lost_stolen", route="action"),
            ),
        ]
    )
    app = _app_with_classifier(tmp_path, classifier, knowledge=knowledge)
    client = authed_from_app(tmp_path, app)

    created = client.post("/v1/conversations", json={"channel": "text", "persona_id": "pers_marek"})
    conversation_id = created.json()["conversation_id"]

    say(client, conversation_id, "Zgubiłem kartę")
    assert knowledge.queries == []

    # Stub/Scripted uznałby to za knowledge — aktywny flow musi wygrać.
    events = say(client, conversation_id, "Ile kosztuje wypłata z bankomatu za granicą?")
    assert knowledge.queries == []
    assert events[-1][1]["route"] == "action"
    # Niezrozumiała zgoda → dopytanie flow, nie cytat z taryfy.
    assert "3 procent" not in spoken(events)


def test_active_flow_abandon_topic_change_closes_without_commit(tmp_path: Path) -> None:
    """REV-01/07 + U-1: zmiana tematu zamyka flow bez commit; kolejna tura → knowledge."""
    knowledge = RecordingKnowledge(delegate=True)
    bank = RecordingBank()
    app = _app_with_classifier(tmp_path, _action_classifier(), knowledge=knowledge, bank=bank)
    client = authed_from_app(tmp_path, app)

    created = client.post("/v1/conversations", json={"channel": "text", "persona_id": "pers_marek"})
    conversation_id = created.json()["conversation_id"]

    say(client, conversation_id, "Zgubiłem kartę")
    cancel = say(client, conversation_id, "Inne pytanie")
    assert "przerywam" in spoken(cancel).lower()
    assert cancel[-1][1]["route"] == "action"
    assert knowledge.queries == []
    assert "commit" not in bank.phases
    assert "prepare" in bank.phases

    # Po anulowaniu — pytanie wiedzowe idzie do KnowledgeClient (REV-07).
    fees = say(client, conversation_id, "Ile kosztuje wypłata z bankomatu za granicą?")
    assert "3 procent" in spoken(fees)
    assert knowledge.queries  # search wykonane
    assert fees[-1][1]["route"] == "knowledge"
    assert "commit" not in bank.phases


def test_active_flow_anuluj_in_selecting_card_closes_without_commit(tmp_path: Path) -> None:
    """REV-03 + U-1: anuluj przy wyborze karty zamyka flow, bez commit."""
    knowledge = RecordingKnowledge()
    bank = RecordingBank()
    app = _app_with_classifier(tmp_path, _action_classifier(), knowledge=knowledge, bank=bank)
    client = authed_from_app(tmp_path, app)

    # pers_lena ma kilka kart → selecting_card.
    created = client.post("/v1/conversations", json={"channel": "text", "persona_id": "pers_lena"})
    conversation_id = created.json()["conversation_id"]

    start_events = say(client, conversation_id, "Zgubiłem kartę")
    spoken_start = spoken(start_events).lower()
    assert "która" in spoken_start or "ostatnie cztery" in spoken_start

    cancel = say(client, conversation_id, "anuluj")
    spoken_cancel = spoken(cancel).lower()
    assert "przerywam" in spoken_cancel or "nie zastrzegam" in spoken_cancel
    assert knowledge.queries == []
    assert "commit" not in bank.phases


@pytest.mark.parametrize(
    "phrase",
    [
        "nie chcę zastrzegać",
        "wróć do menu",
        "cofnij",
        "zapomnij",
    ],
)
def test_active_flow_abandon_phrases_close_without_commit(tmp_path: Path, phrase: str) -> None:
    """U-3: frazy porzucenia zamykają awaiting_confirmation bez commit."""
    bank = RecordingBank()
    app = _app_with_classifier(tmp_path, _action_classifier(), bank=bank)
    client = authed_from_app(tmp_path, app)

    created = client.post("/v1/conversations", json={"channel": "text", "persona_id": "pers_marek"})
    conversation_id = created.json()["conversation_id"]

    say(client, conversation_id, "Zgubiłem kartę")
    cancel = say(client, conversation_id, phrase)
    spoken_cancel = spoken(cancel).lower()
    assert "przerywam" in spoken_cancel or "nie zastrzegam" in spoken_cancel
    assert cancel[-1][1]["route"] == "action"
    assert "commit" not in bank.phases
    assert "prepare" in bank.phases

    # Porzucony flow nie potwierdza się „tak”.
    after = say(client, conversation_id, "tak")
    assert "zastrzeż" not in spoken(after).lower() and "zastrzeg" not in spoken(after).lower()
    assert "commit" not in bank.phases


class ScopeRecordingKnowledge:
    """Zapisuje zakres wyszukiwania, który tura faktycznie wysyła do Raggera."""

    def __init__(self) -> None:
        self.calls: list[tuple[list[str], int, str]] = []

    async def search(
        self, query: str, *, groups: list[str], top_k: int, trace_id: str
    ) -> SearchResult:
        self.calls.append((list(groups), top_k, trace_id))
        return SearchResult(status="no_evidence", hits=[])


def test_turn_searches_only_the_simplybot_group_with_fresh_trace_ids(tmp_path: Path) -> None:
    """D-62: tylko grupa „simplybot”; opłaty top_k=10 (odpowiadacz dostaje 3); trace_id na turę."""
    knowledge = ScopeRecordingKnowledge()
    classifier = ScriptedClassifier(
        [],
        default=Classification(
            intent="fees_question", route="knowledge", search_query="opłata za kartę"
        ),
    )
    app = _app_with_classifier(tmp_path, classifier, knowledge=knowledge)
    client = authed_from_app(tmp_path, app)
    conversation_id = start(client)
    app.state.store.get(conversation_id).product_id = "pko_konto_dla_mlodych"

    say(client, conversation_id, "ile kosztuje karta")
    say(client, conversation_id, "a ile kosztuje przelew")

    assert [(groups, top_k) for groups, top_k, _ in knowledge.calls] == [(["simplybot"], 10)] * 2
    trace_ids = [trace_id for _, _, trace_id in knowledge.calls]
    assert all(trace_ids) and len(set(trace_ids)) == 2


def test_knowledge_without_search_query_clarifies_without_search(tmp_path: Path) -> None:
    """REV-02/04: brak search_query → dopytanie, KnowledgeClient nie wołany."""
    knowledge = RecordingKnowledge()
    classifier = ScriptedClassifier(
        [
            (
                "opłaty",
                Classification(intent="fees_question", route="knowledge", search_query=None),
            ),
        ]
    )
    app = _app_with_classifier(tmp_path, classifier, knowledge=knowledge)
    client = authed_from_app(tmp_path, app)
    conversation_id = start(client)
    app.state.store.get(conversation_id).product_id = "pko_konto_dla_mlodych"

    events = say(client, conversation_id, "Powiedz mi o opłaty")
    assert knowledge.queries == []
    answer = spoken(events).lower()
    assert "doprecyzować" in answer or "pewien" in answer
    assert events[-1][1]["route"] == "knowledge"
    assert events[-1][1]["citations"] == []


@pytest.mark.parametrize("pii_only", ["44051401359", "jan@example.com", "4111 1111 1111 1111"])
def test_search_query_that_is_only_pii_clarifies_instead_of_searching(
    tmp_path: Path, pii_only: str
) -> None:
    """Po redakcji zostaje sam znacznik ([pesel], ****): to nie jest pytanie do Raggera."""
    knowledge = RecordingKnowledge()
    classifier = ScriptedClassifier(
        [
            (
                "opłaty",
                Classification(intent="fees_question", route="knowledge", search_query=pii_only),
            ),
        ]
    )
    app = _app_with_classifier(tmp_path, classifier, knowledge=knowledge)
    client = authed_from_app(tmp_path, app)
    conversation_id = start(client)
    app.state.store.get(conversation_id).product_id = "pko_konto_dla_mlodych"

    events = say(client, conversation_id, "opłaty")
    assert knowledge.queries == []
    answer = spoken(events).lower()
    assert "doprecyzować" in answer or "pewien" in answer
    assert events[-1][1]["citations"] == []


def test_knowledge_search_query_is_pii_redacted(tmp_path: Path) -> None:
    """REV-02/06: do KnowledgeClient idzie search_query po redakcji PII, nie surowy PESEL/email."""
    knowledge = RecordingKnowledge()
    classifier = ScriptedClassifier(
        [
            (
                "pesel",
                Classification(
                    intent="fees_question",
                    route="knowledge",
                    search_query="opłata za kartę pesel 44051401359 email jan@example.com",
                ),
            ),
        ]
    )
    app = _app_with_classifier(tmp_path, classifier, knowledge=knowledge)
    client = authed_from_app(tmp_path, app)
    conversation_id = start(client)
    app.state.store.get(conversation_id).product_id = "pko_konto_dla_mlodych"

    say(client, conversation_id, "Mam pytanie pesel")
    assert len(knowledge.queries) == 1
    sent = knowledge.queries[0]
    assert "44051401359" not in sent
    assert "jan@example.com" not in sent
    assert "[pesel]" in sent
    assert "[email]" in sent


def test_final_exposes_product_id_after_account_declaration(tmp_path: Path) -> None:
    """Wire: deklaracja konta → conversation.product_id w SSE final (UI chip)."""
    classifier = ScriptedClassifier(
        [],
        default=Classification(intent="unclear", route="meta", confidence=0.3),
    )
    app = _app_with_classifier(tmp_path, classifier)
    client = authed_from_app(tmp_path, app)
    created = client.post("/v1/conversations", json={"channel": "text"})
    assert created.status_code == 201
    body = created.json()
    assert body["product_id"] is None
    conversation_id = body["conversation_id"]

    events = say(client, conversation_id, "moje konto to konto dla młodych")
    assert events[-1][0] == "final"
    assert events[-1][1]["product_id"] == "pko_konto_dla_mlodych"
    assert "Konto dla Młodych" in spoken(events)
