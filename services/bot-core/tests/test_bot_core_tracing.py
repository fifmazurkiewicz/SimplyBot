"""EVAL-04 / R-09: trace'y Langfuse bez PII i sekretów, bez wpływu na rozmowę."""

import json
from itertools import count
from pathlib import Path
from typing import Any, cast
from uuid import UUID

import httpx
import pytest
from bot_core.classifier import Classification
from bot_core.config import Settings
from bot_core.knowledge import FakeKnowledgeClient
from bot_core.llm_classifier import PROMPT
from bot_core.redaction import redact
from bot_core.tracing import LangfuseTracer, NullTracer, create_tracer
from fastapi import FastAPI
from fastapi.testclient import TestClient

from .auth_helpers import authed_client

PUBLIC = "pk-lf-test-public-0001"
SECRET = "sk-lf-test-secret-0002"  # noqa: S105


class Capture:
    """Fake Langfuse: zapisuje requesty, opcjonalnie zwraca błąd."""

    def __init__(self, status: int = 207) -> None:
        self.requests: list[httpx.Request] = []
        self.status = status
        self.transport = httpx.MockTransport(self._handle)

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(self.status, json={"successes": [], "errors": []})

    def events(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for request in self.requests:
            out.extend(json.loads(request.content)["batch"])
        return out

    def raw(self) -> str:
        return "".join(
            request.content.decode() + str(request.url) + str(dict(request.headers))
            for request in self.requests
        )


def tracer_for(capture: Capture) -> LangfuseTracer:
    return LangfuseTracer(
        PUBLIC,
        SECRET,
        "http://localhost:3000",
        environment="test",
        version="v1",
        transport=capture.transport,
    )


class FixedClassifier:
    def __init__(self, result: Classification | Exception) -> None:
        self.result = result

    def classify(self, text: str) -> Classification:
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def make_client(tmp_path: Path, tracer: Any, classifier: Any) -> TestClient:
    return authed_client(
        tmp_path,
        classifier=classifier,
        knowledge_client=FakeKnowledgeClient(),
        tracer=tracer,
    )


def talk(client: TestClient, *utterances: str, product_id: str | None = None) -> str:
    conversation_id: str = client.post("/v1/conversations", json={"channel": "text"}).json()[
        "conversation_id"
    ]
    cast(FastAPI, client.app).state.store.get(conversation_id).product_id = product_id
    for text in utterances:
        response = client.post(f"/v1/conversations/{conversation_id}/turns", json={"text": text})
        assert response.status_code == 200
    return conversation_id


CLASSIFICATION = Classification(
    intent="fees_question",
    route="knowledge",
    search_query="Opłata za wypłaty z bankomatu",
    intents=("fees_question",),
    confidence=0.91,
    slots={"fee_topic": "atm"},
)


def test_conversation_trace_has_turn_and_stage_spans(tmp_path: Path) -> None:
    capture = Capture()
    tracer = tracer_for(capture)
    client = make_client(tmp_path, tracer, FixedClassifier(CLASSIFICATION))
    conversation_id = talk(
        client, "Ile kosztuje wypłata z bankomatu?", product_id="pko_konto_za_zero"
    )
    tracer.flush()

    events = capture.events()
    trace = next(e for e in events if e["type"] == "trace-create")["body"]
    assert trace["id"] == conversation_id and trace["sessionId"] == conversation_id
    turn = next(e for e in events if e["body"].get("name") == "turn")["body"]
    stages = {
        e["body"]["name"]: e for e in events if e["body"].get("parentObservationId") == turn["id"]
    }
    assert set(stages) == {"classify", "knowledge", "router", "respond"}
    classify = stages["classify"]
    assert classify["type"] == "generation-create"
    assert classify["body"]["output"]["intent"] == "fees_question"
    assert classify["body"]["output"]["confidence"] == 0.91
    assert classify["body"]["output"]["slot_names"] == ["fee_topic"]  # nazwy, bez wartości
    assert classify["body"]["metadata"]["prompt_version"] == tracer._version
    assert stages["router"]["body"]["output"]["route"] == "knowledge"
    assert "doc_ids" in stages["knowledge"]["body"]["output"]  # id dokumentów, bez treści
    assert stages["respond"]["body"]["output"]  # odpowiedź obecna (po redakcji)
    assert capture.requests[0].url.path == "/api/public/ingestion"
    assert capture.requests[0].headers["authorization"].startswith("Basic ")


@pytest.mark.parametrize(
    ("classification", "utterance", "expected_route"),
    [
        (CLASSIFICATION, "tak", "action"),
        (
            Classification(intent="fraud_report", route="escalation", confidence=0.99),
            "ktoś ukradł moje dane",
            "escalation",
        ),
    ],
    ids=["flow-continuation", "flow-interruption"],
)
def test_active_flow_turn_is_included_in_langfuse_trace(
    classification: Classification, utterance: str, expected_route: str
) -> None:
    import asyncio

    from bot_core.bank_client import FakeBankClient
    from bot_core.config import Settings
    from bot_core.conversations import ConversationStore
    from bot_core.escalation import EscalationStore
    from bot_core.flows import FlowEngine, FlowStateStore
    from bot_core.knowledge import FakeKnowledgeClient
    from bot_core.turns import TurnDeps, run_turn

    capture = Capture()
    tracer = tracer_for(capture)
    conversation = ConversationStore().create("text", "pers_marek", None, owner_account_id="test")
    engine = FlowEngine(FakeBankClient(), FlowStateStore())
    settings = Settings(
        _env_file=None,
        environment="test",
        knowledge_client="fake",
        classifier_backend="stub",
        timeout_classify_s=1,
        filler_after_s=0.05,
        timeout_first_sentence_s=1,
    )
    deps = TurnDeps(
        settings=settings,
        classifier=tracer.wrap_classifier(FixedClassifier(classification)),
        knowledge=FakeKnowledgeClient(),
        escalation_store=EscalationStore(),
        flow_engine=engine,
        tracer=tracer,
    )

    async def run() -> list[Any]:
        assert (await engine.start_flow("card_lost_stolen", conversation)).active
        return [event async for event in run_turn(conversation, utterance, deps)]

    events = asyncio.run(run())
    tracer.flush()

    assert events[-1].kind == "final"
    assert events[-1].classification is not None
    assert events[-1].classification.route == expected_route
    trace = next(event["body"] for event in capture.events() if event["type"] == "trace-create")
    assert trace["id"] == conversation.conversation_id
    turn = next(
        event["body"]
        for event in capture.events()
        if event["type"] == "span-create" and event["body"]["name"] == "turn"
    )
    stages = {
        event["body"]["name"]
        for event in capture.events()
        if event["body"].get("parentObservationId") == turn["id"]
    }
    assert {"classify", "router", "respond"} <= stages


def test_classification_cost_is_sent_from_openrouter_usage(tmp_path: Path) -> None:
    from dataclasses import replace
    from decimal import Decimal

    capture = Capture()
    tracer = tracer_for(capture)
    costed = replace(CLASSIFICATION, cost_usd=Decimal("0.0004"))
    client = make_client(tmp_path, tracer, FixedClassifier(costed))
    talk(client, "Ile kosztuje wypłata z bankomatu?")
    tracer.flush()
    generation = next(e for e in capture.events() if e["type"] == "generation-create")["body"]
    assert generation["costDetails"] == {"total": 0.0004}
    assert generation["startTime"] <= generation["endTime"]


def test_pan_nrb_pesel_and_secrets_never_leave_the_process(tmp_path: Path) -> None:
    capture = Capture()
    tracer = tracer_for(capture)
    leaky = Classification(intent="unclear", route="meta", intents=("unclear",), confidence=0.2)
    client = make_client(tmp_path, tracer, FixedClassifier(leaky))
    talk(
        client,
        "Karta 4111 1111 1111 1111, konto PL61 1090 1014 0000 0712 1981 2874, "
        "PESEL 44051401359, mail jan@example.com, PIN to 4821, "
        f"klucz {SECRET} i token abcdefghijklmnopqrstuvwxyz0123456789",
    )
    tracer.flush()
    raw = capture.raw()
    for forbidden in (
        "4111 1111 1111 1111",
        "4111111111111111",
        "1090 1014",
        "44051401359",
        "jan@example.com",
        # „4821” samo trafia losowo do identyfikatorów w batchu (flaky); wyciek to PIN w kontekście.
        "PIN to 4821",
        SECRET,
        "abcdefghijklmnopqrstuvwxyz0123456789",
    ):
        assert forbidden not in raw
    # Klucze służą tylko do uwierzytelnienia (nagłówek), nie trafiają do treści.
    assert PUBLIC not in json.dumps(capture.events())
    assert "[PAN]" in raw and "[NRB]" in raw and "[PESEL]" in raw


def test_spoken_digit_sequences_from_asr_are_redacted() -> None:
    assert "cztery" not in redact("numer karty cztery jeden jeden jeden jeden jeden jeden")
    assert redact("mam dwa konta") == "mam dwa konta"  # krótkie liczby bez zmian
    assert redact("końcówka 1234, kwota 1500 zł") == "końcówka 1234, kwota 1500 zł"


def test_tool_call_spans_carry_no_arguments_or_results(tmp_path: Path) -> None:
    from bot_core.tracing import record_tool_call

    capture = Capture()
    tracer = tracer_for(capture)

    class ToolingClassifier:
        def classify(self, text: str) -> Classification:
            record_tool_call("block_card", "ok", 0.12)
            return CLASSIFICATION

    client = make_client(tmp_path, tracer, ToolingClassifier())
    talk(client, "zablokuj kartę")
    tracer.flush()
    tool = next(e for e in capture.events() if e["body"].get("name") == "tool:block_card")["body"]
    assert tool["metadata"] == {"status": "ok"}
    assert "input" not in tool and "output" not in tool


def test_langfuse_outage_does_not_break_the_conversation(tmp_path: Path) -> None:
    capture = Capture(status=500)
    tracer = tracer_for(capture)
    client = make_client(tmp_path, tracer, FixedClassifier(CLASSIFICATION))
    response = client.post("/v1/conversations", json={"channel": "text"})
    conversation_id = response.json()["conversation_id"]
    turn = client.post(
        f"/v1/conversations/{conversation_id}/turns", json={"text": "opłaty za kartę"}
    )
    assert turn.status_code == 200 and "event: final" in turn.text
    tracer.flush()
    assert capture.requests  # próbowano wysłać, awaria została połknięta


def test_network_exception_in_sender_does_not_break_the_conversation(tmp_path: Path) -> None:
    def boom(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    tracer = LangfuseTracer(
        PUBLIC, SECRET, "http://localhost:3000", transport=httpx.MockTransport(boom)
    )
    client = make_client(tmp_path, tracer, FixedClassifier(CLASSIFICATION))
    talk(client, "opłaty za kartę")
    tracer.flush()  # nie wisi: worker oznacza zadanie jako wykonane mimo błędu


def test_classifier_failure_is_traced_as_error_and_turn_still_ends(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # CI regression: a technical UUID may contain the same digits as a synthetic PIN.
    ids = count(UUID("12340000-0000-4000-8000-000000000000").int)
    monkeypatch.setattr("bot_core.tracing.uuid.uuid4", lambda: UUID(int=next(ids)))
    capture = Capture()
    tracer = tracer_for(capture)
    client = make_client(tmp_path, tracer, FixedClassifier(RuntimeError("provider said: PIN 1234")))
    conversation_id = talk(client, "cokolwiek")
    tracer.flush()
    classify = next(e for e in capture.events() if e["body"].get("name") == "classify")["body"]
    assert classify["level"] == "ERROR"
    assert classify["statusMessage"] == "RuntimeError"  # nazwa klasy, bez treści wyjątku
    # Inspect every event body field except technical identifiers, including nested
    # metadata/output; a UUID collision is not a disclosure of exception content.
    bodies = [
        {
            key: value
            for key, value in event["body"].items()
            if key not in {"id", "traceId", "sessionId", "parentObservationId"}
        }
        for event in capture.events()
    ]
    content = json.dumps(bodies, ensure_ascii=False)
    assert "1234" not in content
    assert "provider said" not in content
    assert "1234" in conversation_id  # regression fixture really contains the collision
    assert capture.requests


def test_scores_from_simulator_attach_to_conversation_trace() -> None:
    capture = Capture()
    tracer = tracer_for(capture)
    tracer.score("conv123", "task_success", 1.0, comment="Karta 4111 1111 1111 1111 zablokowana")
    tracer.score("conv123", "Bad Name!", 1.0)  # niepoprawna nazwa: odrzucona
    tracer.score("conv123", "intent_accuracy", float("nan"))  # NaN: odrzucone
    tracer.flush()
    scores = [e["body"] for e in capture.events() if e["type"] == "score-create"]
    assert len(scores) == 1
    assert scores[0]["traceId"] == "conv123" and scores[0]["value"] == 1.0
    assert "4111" not in scores[0]["comment"]


def test_both_keys_use_cloud_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LANGFUSE_HOST", raising=False)
    capture = Capture()
    settings = Settings(
        _env_file=None,
        environment="test",
        LANGFUSE_PUBLIC_KEY=PUBLIC,
        LANGFUSE_SECRET_KEY=SECRET,
    )
    tracer = create_tracer(settings, PROMPT, transport=capture.transport)
    assert isinstance(tracer, LangfuseTracer)
    tracer.score("conv123", "task_success", 1.0)
    tracer.flush()
    assert [str(request.url) for request in capture.requests] == [
        "https://cloud.langfuse.com/api/public/ingestion"
    ]


@pytest.mark.parametrize("public,secret", [("", ""), (PUBLIC, ""), ("", SECRET)])
def test_disabled_without_keys_and_no_network(tmp_path: Path, public: str, secret: str) -> None:
    capture = Capture()
    settings = Settings(
        _env_file=None,
        environment="test",
        LANGFUSE_PUBLIC_KEY=public,
        LANGFUSE_SECRET_KEY=secret,
    )
    tracer = create_tracer(settings, PROMPT, transport=capture.transport)
    assert isinstance(tracer, NullTracer)
    client = make_client(tmp_path, tracer, FixedClassifier(CLASSIFICATION))
    talk(client, "opłaty za kartę")
    tracer.score("conv123", "task_success", 1.0)
    assert capture.requests == []


@pytest.mark.parametrize("host", ["http://langfuse.example.com", "ftp://localhost", "nonsense"])
def test_remote_host_without_tls_is_refused(host: str) -> None:
    settings = Settings(
        _env_file=None,
        environment="test",
        LANGFUSE_PUBLIC_KEY=PUBLIC,
        LANGFUSE_SECRET_KEY=SECRET,
        LANGFUSE_HOST=host,
    )
    assert isinstance(create_tracer(settings, PROMPT), NullTracer)


def test_enabled_with_both_keys_and_https_or_localhost() -> None:
    for host in ("https://cloud.langfuse.com", "http://localhost:3000"):
        settings = Settings(
            _env_file=None,
            environment="test",
            LANGFUSE_PUBLIC_KEY=PUBLIC,
            LANGFUSE_SECRET_KEY=SECRET,
            LANGFUSE_HOST=host,
        )
        assert isinstance(create_tracer(settings, PROMPT), LangfuseTracer)


def test_batch_containing_a_langfuse_key_is_dropped() -> None:
    capture = Capture()
    # Klucz o kształcie, którego redakcja nie zna: ostatnią zaporą jest porównanie z kluczami.
    tracer = LangfuseTracer(
        "plainpublic1", "plainsecret99", "http://localhost:3000", transport=capture.transport
    )
    tracer.score("conv", "task_success", 1.0, comment="wyciek plainsecret99")
    tracer.score("conv", "task_success", 1.0, comment="bez wycieku")
    tracer.flush()
    comments = [e["body"]["comment"] for e in capture.events()]
    assert comments == ["bez wycieku"]
