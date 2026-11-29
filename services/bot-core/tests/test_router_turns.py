"""Router tury CORE-05: knowledge / action→flow / escalation; aktywny flow wygrywa."""

from __future__ import annotations

import json
from dataclasses import replace
from typing import Any

from bot_core.classifier import Classification, StubClassifier
from bot_core.config import Settings
from bot_core.knowledge import SearchResult
from bot_core.main import create_app
from fastapi.testclient import TestClient

FAST = {"filler_after_s": 0.05, "timeout_knowledge_s": 0.2, "timeout_first_sentence_s": 1.0}


def settings(**overrides: Any) -> Settings:
    return Settings(_env_file=None, environment="test", **{**FAST, **overrides})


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
    def __init__(self) -> None:
        self.queries: list[str] = []

    async def search(
        self, query: str, *, groups: list[str], top_k: int, trace_id: str
    ) -> SearchResult:
        self.queries.append(query)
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


def _app_with_classifier(classifier: Any, *, knowledge: Any | None = None) -> Any:
    app = create_app(settings(), knowledge_client=knowledge)
    app.state.turn_deps = replace(app.state.turn_deps, classifier=classifier)
    return app


def test_knowledge_route_answers_with_citation_from_fake_client() -> None:
    """R-05: trasa knowledge → cytat z FakeKnowledgeClient."""
    client = TestClient(create_app(settings()))
    conversation_id = start(client)

    events = say(client, conversation_id, "Ile kosztuje wypłata z bankomatu za granicą?")

    answer = spoken(events)
    assert "3 procent" in answer
    assert "Źródło:" in answer
    final = events[-1][1]
    assert final["route"] == "knowledge"
    assert final["citations"]
    assert final["escalation_reason"] is None


def test_action_route_runs_full_block_card_flow_via_turns() -> None:
    """IND-REV-02: route=action → start_flow; zgoda → commit (FakeBankClient)."""
    classifier = ScriptedClassifier(
        [
            (
                "zgubiłem kartę",
                Classification(intent="card_lost_stolen", route="action"),
            ),
        ]
    )
    app = _app_with_classifier(classifier)
    client = TestClient(app)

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


def test_escalation_route_ends_safely_without_knowledge_search() -> None:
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
    client = TestClient(_app_with_classifier(classifier, knowledge=knowledge))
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


def test_active_flow_wins_over_new_knowledge_intent() -> None:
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
    app = _app_with_classifier(classifier, knowledge=knowledge)
    client = TestClient(app)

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
