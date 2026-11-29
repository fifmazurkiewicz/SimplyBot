"""CORE-09: eskalacja fraud / złość / 2× unclear → koniec + zgłoszenie (D-46)."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

from auth_helpers import (
    ADMIN_LOGIN,
    ADMIN_PASSWORD,
    USER_LOGIN,
    USER_PASSWORD,
    login,
    seed_accounts,
)
from auth_helpers import settings as auth_settings
from bot_core.bank_client import FakeBankClient, PromptSafeResult
from bot_core.classifier import Classification, StubClassifier
from bot_core.config import Settings
from bot_core.knowledge import SearchResult
from bot_core.main import create_app
from fastapi.testclient import TestClient

FAST = {"filler_after_s": 0.05, "timeout_knowledge_s": 0.2, "timeout_first_sentence_s": 1.0}


def settings(tmp_path: Path | None = None, **overrides: Any) -> Settings:
    if tmp_path is None:
        return Settings(_env_file=None, **{"environment": "test", **FAST, **overrides})
    return auth_settings(tmp_path, **overrides)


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


def start(client: TestClient, *, persona_id: str | None = None) -> str:
    body: dict[str, Any] = {"channel": "text"}
    if persona_id is not None:
        body["persona_id"] = persona_id
    response = client.post("/v1/conversations", json=body)
    assert response.status_code == 201
    conversation_id: str = response.json()["conversation_id"]
    return conversation_id


def say(client: TestClient, conversation_id: str, text: str) -> list[tuple[str, Any]]:
    response = client.post(f"/v1/conversations/{conversation_id}/turns", json={"text": text})
    assert response.status_code == 200
    return parse_sse(response.text)


def spoken(events: list[tuple[str, Any]]) -> str:
    return " ".join(data["text"] for name, data in events if name == "sentence")


class ScriptedClassifier:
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
    def __init__(self, inner: FakeBankClient | None = None) -> None:
        self._inner = inner or FakeBankClient()
        self.phases: list[str | None] = []
        self.tools: list[str] = []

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
        self.tools.append(name)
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


class RecordingKnowledge:
    def __init__(self) -> None:
        self.queries: list[str] = []

    async def search(
        self, query: str, *, groups: list[str], top_k: int, trace_id: str
    ) -> SearchResult:
        self.queries.append(query)
        return SearchResult(status="no_evidence", hits=[])


def _app(
    tmp_path: Path,
    classifier: Any,
    *,
    knowledge: Any | None = None,
    bank: Any | None = None,
) -> Any:
    app = create_app(settings(tmp_path), knowledge_client=knowledge, bank_client=bank)
    seed_accounts(app)
    app.state.turn_deps = replace(app.state.turn_deps, classifier=classifier)
    return app


def _client(
    tmp_path: Path,
    classifier: Any,
    *,
    knowledge: Any | None = None,
    bank: Any | None = None,
    role: str = "admin",
) -> TestClient:
    client = TestClient(_app(tmp_path, classifier, knowledge=knowledge, bank=bank))
    if role == "admin":
        login(client, ADMIN_LOGIN, ADMIN_PASSWORD)
    else:
        login(client, USER_LOGIN, USER_PASSWORD)
    return client


def test_fraud_escalates_immediately_without_bank_actions(tmp_path: Path) -> None:
    """Fraud → natychmiastowa eskalacja, zero narzędzi bankowych, wpis w magazynie."""
    bank = RecordingBank()
    knowledge = RecordingKnowledge()
    classifier = ScriptedClassifier(
        [
            (
                "podszywa",
                Classification(intent="fraud_report", route="action"),
            ),
        ]
    )
    client = _client(tmp_path, classifier, knowledge=knowledge, bank=bank)
    conversation_id = start(client)

    events = say(
        client,
        conversation_id,
        "Ktoś podszywa się pod bank i kazał zainstalować aplikację",
    )

    final = events[-1][1]
    assert final["route"] == "escalation"
    assert final["end_conversation"] is True
    assert final["escalation_reason"] == "fraud_report"
    assert "konsultant" in spoken(events).lower()
    assert bank.tools == []
    assert bank.phases == []
    assert knowledge.queries == []

    after = client.post(f"/v1/conversations/{conversation_id}/turns", json={"text": "Halo?"})
    assert after.status_code == 409

    listed = client.get("/v1/escalations")
    assert listed.status_code == 200
    items = listed.json()["escalations"]
    assert len(items) == 1
    assert items[0]["conversation_id"] == conversation_id
    assert items[0]["reason"] == "fraud_report"
    assert items[0]["summary"]
    assert items[0]["transcript"]


def test_two_misunderstandings_then_escalate(tmp_path: Path) -> None:
    """2 dopytania przy unclear, trzecia → eskalacja bez KnowledgeClient."""
    knowledge = RecordingKnowledge()
    classifier = ScriptedClassifier(
        [
            ("yyy", Classification(intent="unclear", route="meta")),
            ("szsz", Classification(intent="unclear", route="meta")),
            ("kartkonnie", Classification(intent="unclear", route="meta")),
        ]
    )
    client = _client(tmp_path, classifier, knowledge=knowledge)
    conversation_id = start(client)

    first = say(client, conversation_id, "Yyy, ten, kartkonnie")
    assert first[-1][1]["route"] == "meta"
    assert first[-1][1]["end_conversation"] is False
    spoken_first = spoken(first).lower()
    assert "powtórz" in spoken_first or "nie dosłyszałem" in spoken_first

    second = say(client, conversation_id, "To mi zablo… to, szsz")
    assert second[-1][1]["end_conversation"] is False
    assert second[-1][1].get("escalation_reason") is None

    third = say(client, conversation_id, "No to tamto, szsz…")
    final = third[-1][1]
    assert final["route"] == "escalation"
    assert final["end_conversation"] is True
    assert final["escalation_reason"] == "misunderstanding"
    assert knowledge.queries == []

    listed = client.get("/v1/escalations").json()["escalations"]
    assert any(e["reason"] == "misunderstanding" for e in listed)


def test_escalation_interrupts_active_flow_without_commit(tmp_path: Path) -> None:
    """Aktywny flow + fraud → clear bez commit, eskalacja."""
    bank = RecordingBank()
    classifier = ScriptedClassifier(
        [
            (
                "zgubiłem kartę",
                Classification(intent="card_lost_stolen", route="action"),
            ),
            (
                "podszywa",
                Classification(intent="fraud_report", route="action"),
            ),
        ]
    )
    client = _client(tmp_path, classifier, bank=bank)
    conversation_id = start(client, persona_id="pers_marek")

    start_events = say(client, conversation_id, "Zgubiłem kartę")
    assert start_events[-1][1]["route"] == "action"
    assert "prepare" in bank.phases
    assert "commit" not in bank.phases

    esc = say(client, conversation_id, "Ktoś podszywa się pod bank")
    final = esc[-1][1]
    assert final["route"] == "escalation"
    assert final["end_conversation"] is True
    assert final["escalation_reason"] == "fraud_report"
    assert "commit" not in bank.phases

    # Flow nie może zostać „doklikany” po eskalacji.
    after = client.post(f"/v1/conversations/{conversation_id}/turns", json={"text": "tak"})
    assert after.status_code == 409


def test_caller_anger_escalates_and_stores_ticket(tmp_path: Path) -> None:
    """Złość rozmówcy (intent caller_anger) → eskalacja + zgłoszenie."""
    classifier = ScriptedClassifier(
        [
            (
                "wściekły",
                Classification(intent="caller_anger", route="escalation"),
            ),
        ]
    )
    client = _client(tmp_path, classifier)
    conversation_id = start(client)

    events = say(client, conversation_id, "Jestem wściekły, chcę człowieka")
    final = events[-1][1]
    assert final["route"] == "escalation"
    assert final["end_conversation"] is True
    assert final["escalation_reason"] == "caller_anger"

    items = client.get("/v1/escalations").json()["escalations"]
    assert items[0]["reason"] == "caller_anger"


def test_escalation_transcript_redacts_pii(tmp_path: Path) -> None:
    """Transkrypt w zgłoszeniu bez surowego PESEL/email/telefonu."""
    classifier = ScriptedClassifier(
        [
            (
                "konsultant",
                Classification(intent="human_agent", route="escalation"),
            ),
        ]
    )
    client = _client(tmp_path, classifier)
    conversation_id = start(client)

    say(
        client,
        conversation_id,
        "Mój PESEL to 44051401359, mail jan@example.com, tel +48 600 700 800 — konsultant",
    )

    items = client.get("/v1/escalations").json()["escalations"]
    assert items[0]["reason"] == "human_agent"
    blob = json.dumps(items[0]["transcript"], ensure_ascii=False)
    assert "44051401359" not in blob
    assert "jan@example.com" not in blob
    assert "600 700 800" not in blob
    assert "[pesel]" in blob
    assert "[email]" in blob
    assert "[telefon]" in blob


def test_suspicious_transaction_escalates_without_bank(tmp_path: Path) -> None:
    """suspicious_transaction ∈ FRAUD_INTENTS → eskalacja bez narzędzi."""
    bank = RecordingBank()
    classifier = ScriptedClassifier(
        [
            (
                "obcą transakcję",
                Classification(intent="suspicious_transaction", route="action"),
            ),
        ]
    )
    client = _client(tmp_path, classifier, bank=bank)
    conversation_id = start(client)

    events = say(client, conversation_id, "Widzę obcą transakcję na koncie")
    final = events[-1][1]
    assert final["route"] == "escalation"
    assert final["escalation_reason"] == "suspicious_transaction"
    assert bank.tools == []


def test_get_escalations_only_in_dev_environments(tmp_path: Path) -> None:
    """GET /v1/escalations: admin 200 w test; user 403; poza local/test → 404."""
    import pytest
    from bot_core.accounts.store import Account
    from bot_core.escalation import EscalationStore
    from bot_core.routers.escalations import list_escalations
    from fastapi import HTTPException

    admin_client = _client(tmp_path, ScriptedClassifier([]), role="admin")
    assert admin_client.get("/v1/escalations").status_code == 200

    user_client = _client(tmp_path, ScriptedClassifier([]), role="user")
    assert user_client.get("/v1/escalations").status_code == 403

    admin = Account(id="a", login="a", role="admin", must_change_password=False)
    with pytest.raises(HTTPException) as exc:
        list_escalations(
            store=EscalationStore(),
            settings=Settings(_env_file=None, environment="production"),
            _admin=admin,
        )
    assert exc.value.status_code == 404
