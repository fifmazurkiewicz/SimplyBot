"""EVAL-04 / D-131: ślady tur w Langfuse (OTLP), pełna treść bez sekretów, bez wpływu na rozmowę."""

import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any, cast

import httpx
import pytest
from bot_core import responder, tracing
from bot_core.classifier import Classification
from bot_core.config import Settings
from bot_core.conversations import ConversationStore
from bot_core.intent_classifier import PROMPT
from bot_core.knowledge import FakeKnowledgeClient
from bot_core.redaction import redact
from bot_core.spans import llm_timings, observation
from bot_core.tracing import LangfuseTracer, NullTracer, create_tracer
from fastapi import FastAPI
from fastapi.testclient import TestClient

from .auth_helpers import authed_client

PUBLIC = "pk-lf-test-public-0001"
SECRET = "sk-lf-test-secret-0002"  # noqa: S105


class Capture:
    """Fake Langfuse: zapisuje requesty, opcjonalnie zwraca błąd."""

    def __init__(self, status: int = 200) -> None:
        self.requests: list[httpx.Request] = []
        self.status = status
        self.transport = httpx.MockTransport(self._handle)

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(self.status, json={})

    def spans(self) -> list[dict[str, Any]]:
        """Spany OTLP z atrybutami spłaszczonymi do słownika."""
        out: list[dict[str, Any]] = []
        for request in self.requests:
            body = json.loads(request.content)
            for resource in body.get("resourceSpans", []):
                for scope in resource["scopeSpans"]:
                    for span in scope["spans"]:
                        attrs = {
                            a["key"]: a["value"].get(
                                "stringValue",
                                [
                                    v["stringValue"]
                                    for v in a["value"].get("arrayValue", {}).get("values", [])
                                ],
                            )
                            for a in span["attributes"]
                        }
                        out.append({**span, "attributes": attrs})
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


def by_name(capture: Capture) -> dict[str, dict[str, Any]]:
    return {span["name"]: span for span in capture.spans()}


def test_each_turn_is_a_trace_keyed_by_the_request_id_sent_to_ragger(tmp_path: Path) -> None:
    capture = Capture()
    tracer = tracer_for(capture)
    client = make_client(tmp_path, tracer, FixedClassifier(CLASSIFICATION))
    conversation_id = client.post("/v1/conversations", json={"channel": "text"}).json()[
        "conversation_id"
    ]
    cast(FastAPI, client.app).state.store.get(conversation_id).product_id = "pko_konto_za_zero"
    for request_id in ("a" * 32, "b" * 32):
        response = client.post(
            f"/v1/conversations/{conversation_id}/turns",
            json={"text": "Ile kosztuje wypłata z bankomatu?"},
            headers={"X-Request-Id": request_id},
        )
        assert response.status_code == 200
    tracer.flush()

    roots = [s for s in capture.spans() if s["name"] == "turn"]
    assert [s["traceId"] for s in roots] == ["a" * 32, "b" * 32]
    attrs = roots[0]["attributes"]
    assert attrs["langfuse.session.id"] == conversation_id
    account = cast(FastAPI, client.app).state.store.get(conversation_id).owner_account_id
    assert attrs["langfuse.user.id"] == account
    assert attrs["langfuse.trace.tags"] == ["channel:text", "doc_group:simplybot"]
    assert attrs["langfuse.trace.metadata.request_id"] == "a" * 32
    assert attrs["langfuse.trace.input"] == "Ile kosztuje wypłata z bankomatu?"
    assert attrs["langfuse.trace.output"]
    stages = [s for s in capture.spans() if s["traceId"] == "a" * 32 and s is not roots[0]]
    assert {"classify", "ragger_search"} <= {s["name"] for s in stages}
    ragger = next(s for s in stages if s["name"] == "ragger_search")
    assert ragger["parentSpanId"] == roots[0]["spanId"]
    assert "query" in ragger["attributes"]["langfuse.observation.input"]
    assert '"text"' in ragger["attributes"]["langfuse.observation.output"]  # treść fragmentów
    assert capture.requests[0].url.path == "/api/public/otel/v1/traces"
    assert capture.requests[0].headers["x-langfuse-ingestion-version"] == "4"


def test_llm_calls_carry_prompt_answer_tokens_and_cost(tmp_path: Path) -> None:
    from bot_core.answer import KnowledgeAnswerer
    from bot_core.openrouter import OpenRouterClient

    def openrouter(request: httpx.Request) -> httpx.Response:
        arguments = {"sentences": ["Odpowiedź."], "sources": [0], "needs_clarification": False}
        call = {"name": "answer_knowledge", "arguments": json.dumps(arguments)}
        return httpx.Response(
            200,
            json={
                "model": "google/gemini-test",
                "choices": [
                    {
                        "finish_reason": "tool_calls",
                        "message": {"tool_calls": [{"type": "function", "function": call}]},
                    }
                ],
                "usage": {
                    "prompt_tokens": 100,
                    "completion_tokens": 7,
                    "total_tokens": 107,
                    "cost": 0.0004,
                },
            },
        )

    capture = Capture()
    tracer = tracer_for(capture)
    client = authed_client(
        tmp_path,
        classifier=FixedClassifier(CLASSIFICATION),
        knowledge_client=FakeKnowledgeClient(),
        tracer=tracer,
        answerer=KnowledgeAnswerer(
            OpenRouterClient("test-key", transport=httpx.MockTransport(openrouter))
        ),
    )
    talk(client, "Ile kosztuje wypłata z bankomatu?", product_id="pko_konto_za_zero")
    tracer.flush()

    llm = by_name(capture)["answer_llm"]["attributes"]
    assert llm["langfuse.observation.type"] == "generation"
    assert llm["langfuse.observation.model.name"] == "google/gemini-test"
    assert "system" in llm["langfuse.observation.input"]
    assert "Odpowied" in llm["langfuse.observation.output"]
    assert json.loads(llm["langfuse.observation.usage_details"]) == {
        "input": 100,
        "output": 7,
        "total": 107,
    }
    assert json.loads(llm["langfuse.observation.cost_details"]) == {"total": 0.0004}


def test_full_content_is_sent_but_secrets_are_not(tmp_path: Path) -> None:
    """D-131: dane osobowe nie są redagowane (nieprodukcyjnie), sekrety zawsze."""
    capture = Capture()
    tracer = tracer_for(capture)
    leaky = Classification(intent="unclear", route="meta", intents=("unclear",), confidence=0.2)
    client = make_client(tmp_path, tracer, FixedClassifier(leaky))
    talk(
        client,
        f"Mail jan@example.com, klucz {SECRET}, Bearer abcdefghijklmnop123 i sk-or-v1-abcdefgh1234",
    )
    tracer.flush()
    content = "".join(request.content.decode() for request in capture.requests)
    assert "jan@example.com" in content
    for secret in (SECRET, PUBLIC, "abcdefghijklmnop123", "sk-or-v1-abcdefgh1234"):
        assert secret not in content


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
    from bot_core.debug_trace import RecordingBankClient
    from bot_core.escalation import EscalationStore
    from bot_core.flows import FlowEngine, FlowStateStore
    from bot_core.turns import TurnDeps, run_turn

    capture = Capture()
    tracer = tracer_for(capture)
    conversation = ConversationStore().create("text", "pers_marek", None, owner_account_id="test")
    engine = FlowEngine(RecordingBankClient(FakeBankClient()), FlowStateStore())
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

    assert events[-1].classification.route == expected_route
    spans = by_name(capture)
    assert {"turn", "classify"} <= set(spans)
    assert spans["turn"]["attributes"]["langfuse.observation.metadata.route"] == expected_route


def test_slow_turn_with_filler_is_still_traced(tmp_path: Path) -> None:
    import asyncio

    class Slow(FakeKnowledgeClient):
        async def search(self, *args: Any, **kwargs: Any) -> Any:
            await asyncio.sleep(0.15)
            return await super().search(*args, **kwargs)

    capture = Capture()
    tracer = tracer_for(capture)
    client = authed_client(
        tmp_path,
        classifier=FixedClassifier(CLASSIFICATION),
        knowledge_client=Slow(),
        tracer=tracer,
    )
    talk(client, "Ile kosztuje wypłata z bankomatu?", product_id="pko_konto_za_zero")
    tracer.flush()
    assert {"turn", "ragger_search"} <= set(by_name(capture))


def test_voice_stt_latency_from_the_gateway_becomes_a_span(tmp_path: Path) -> None:
    capture = Capture()
    tracer = tracer_for(capture)
    client = make_client(tmp_path, tracer, FixedClassifier(CLASSIFICATION))
    created = client.post(
        "/v1/conversations", json={"channel": "voice", "voice_mode": "chained_elevenlabs"}
    ).json()
    client.post(
        f"/v1/conversations/{created['conversation_id']}/turns",
        json={"text": "opłaty za kartę", "client_latency_ms": {"stt_ms": 240}},
    )
    tracer.flush()
    spans = by_name(capture)
    assert spans["stt"]["attributes"]["langfuse.observation.metadata.latency_ms"] == "240"
    assert "voice_mode:chained_elevenlabs" in spans["turn"]["attributes"]["langfuse.trace.tags"]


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


def test_classifier_failure_is_traced_as_error_without_the_exception_text(tmp_path: Path) -> None:
    capture = Capture()
    tracer = tracer_for(capture)
    client = make_client(tmp_path, tracer, FixedClassifier(RuntimeError("provider said: boom")))
    talk(client, "cokolwiek")
    tracer.flush()
    classify = by_name(capture)["classify"]["attributes"]
    assert classify["langfuse.observation.level"] == "ERROR"
    assert classify["langfuse.observation.status_message"] == "RuntimeError"
    assert "provider said" not in capture.raw()


def test_scores_from_simulator_attach_to_conversation_session() -> None:
    capture = Capture()
    tracer = tracer_for(capture)
    tracer.score("conv123", "task_success", 1.0, comment=f"klucz {SECRET} wycięty")
    tracer.score("conv123", "Bad Name!", 1.0)  # niepoprawna nazwa: odrzucona
    tracer.score("conv123", "intent_accuracy", float("nan"))  # NaN: odrzucone
    tracer.flush()
    assert [r.url.path for r in capture.requests] == ["/api/public/scores"]
    score = json.loads(capture.requests[0].content)
    assert score["sessionId"] == "conv123" and score["value"] == 1.0
    assert SECRET not in score["comment"]


def test_turn_ttft_is_sent_as_trace_metadata_and_numeric_score() -> None:
    """D-162: wartość filtrowalna w Langfuse; brak pomiaru nie tworzy oceny ani zera."""
    capture = Capture()
    tracer = tracer_for(capture)
    conversation = ConversationStore().create("text", "pers", None, owner_account_id="t")
    previous = llm_timings.set({"answer_llm_ms": {"llm_request_ms": 2000, "ttft_ms": 500}})
    try:
        tracer.begin_turn(conversation, "pytanie")
        tracer.end_turn(CLASSIFICATION, responder.not_found_in_time("answer_llm"))
    finally:
        llm_timings.reset(previous)
    tracer.flush()

    (root,) = capture.spans()
    assert root["attributes"]["langfuse.observation.metadata.answer_ttft_ms"] == "2500"
    assert "langfuse.observation.metadata.rewrite_ttft_ms" not in root["attributes"]
    (score,) = [
        json.loads(r.content) for r in capture.requests if r.url.path == "/api/public/scores"
    ]
    assert (score["name"], score["value"], score["traceId"]) == (
        "answer_ttft_ms",
        2500,
        root["traceId"],
    )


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
        "https://cloud.langfuse.com/api/public/scores"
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


def test_spoken_digit_sequences_from_asr_are_redacted() -> None:
    """Redakcja transkryptu w magazynie (nie w Langfuse) zostaje."""
    assert "cztery" not in redact("numer karty cztery jeden jeden jeden jeden jeden jeden")
    assert redact("mam dwa konta") == "mam dwa konta"  # krótkie liczby bez zmian
    assert redact("końcówka 1234, kwota 1500 zł") == "końcówka 1234, kwota 1500 zł"


DICTATED_SECRETS = ("4821", "Kotek123", "cvv 123", "4111 1111", "cztery osiem")

# Losowe ID i czasy potrafią przypadkiem zawierać np. „4821” — to nie treść, więc je pomijamy.
_OTLP_ID_AND_TIME_FIELDS = {
    "traceId",
    "spanId",
    "parentSpanId",
    "startTimeUnixNano",
    "endTimeUnixNano",
}
_ID_ATTRIBUTES = {
    "langfuse.session.id",
    "langfuse.user.id",
    "langfuse.trace.metadata.conversation_id",
    "langfuse.trace.metadata.request_id",
}
_RANDOM_ID = re.compile(r"[0-9a-f]{32}|[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")


def _content_strings(node: Any) -> Iterator[str]:
    """Wszystkie klucze i wartości payloadu poza ID i czasami (nowe pola są sprawdzane)."""
    if isinstance(node, dict):
        # Atrybut z ID pomijamy tylko, gdy wartość naprawdę wygląda jak ID.
        if node.get("key") in _ID_ATTRIBUTES and _RANDOM_ID.fullmatch(
            node["value"].get("stringValue", "")
        ):
            return
        for key, value in node.items():
            if key not in _OTLP_ID_AND_TIME_FIELDS:
                yield key
                yield from _content_strings(value)
    elif isinstance(node, list):
        for item in node:
            yield from _content_strings(item)
    else:
        yield str(node)


def leaked_secrets(capture: Capture) -> set[str]:
    strings = [
        text
        for request in capture.requests
        for text in _content_strings(json.loads(request.content))
    ]
    assert strings
    return {secret for secret in DICTATED_SECRETS if any(secret in text for text in strings)}


def send_dictated(tmp_path: Path, utterance: str) -> Capture:
    capture = Capture()
    tracer = tracer_for(capture)
    client = make_client(tmp_path, tracer, FixedClassifier(CLASSIFICATION))
    talk(client, utterance)
    tracer.speech(
        ConversationStore().create("voice", "pers_marek", None, owner_account_id="test"),
        "user",
        utterance,
    )
    tracer.flush()
    return capture


@pytest.mark.parametrize(
    "utterance",
    [
        "mój PIN to 4821",
        "moje hasło to Kotek123!",
        "cvv 123",
        "numer karty 4111 1111 1111 1111",
        "mój pin to cztery osiem dwa jeden",
    ],
)
def test_dictated_secrets_never_reach_langfuse(tmp_path: Path, utterance: str) -> None:
    assert leaked_secrets(send_dictated(tmp_path, utterance)) == set()


@pytest.mark.parametrize("secret", DICTATED_SECRETS)
@pytest.mark.parametrize(
    "attribute", ["langfuse.observation.input", "langfuse.trace.metadata.request_id"]
)
def test_leak_check_detects_a_secret_injected_into_an_attribute(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, attribute: str, secret: str
) -> None:
    """Kontrola samego testu: wyciek w atrybucie (także „od ID”) musi zostać wykryty."""
    real_otlp = tracing._otlp

    def leaking_otlp(*args: Any) -> dict[str, Any]:
        body = real_otlp(*args)
        body["attributes"].append(
            {"key": attribute, "value": {"stringValue": f"przeciek: {secret}"}}
        )
        return body

    monkeypatch.setattr(tracing, "_otlp", leaking_otlp)
    assert leaked_secrets(send_dictated(tmp_path, "opłaty za kartę")) == {secret}


def test_abandoned_turn_is_still_sent_with_its_unfinished_work() -> None:
    capture = Capture()
    tracer = tracer_for(capture)
    conversation = ConversationStore().create("text", "pers_marek", None, owner_account_id="test")
    tracer.begin_turn(conversation, "pytanie")
    pending = observation("answer_llm", generation=True, input="prompt")
    pending.__enter__()  # wątek jeszcze pracuje, gdy klient się rozłącza
    tracer.abort_turn()
    tracer.abort_turn()  # drugi raz nic nie wysyła
    tracer.flush()

    spans = by_name(capture)
    assert len(capture.requests) == 1
    assert spans["turn"]["attributes"]["langfuse.observation.level"] == "ERROR"
    assert spans["answer_llm"]["attributes"]["langfuse.observation.status_message"] == "unfinished"


def test_ragger_gets_the_same_session_user_and_request_ids() -> None:
    import asyncio

    import logbuffer
    from bot_core.ragger_client import _add_correlation

    request = httpx.Request("POST", "http://ragger/v1/search")
    with logbuffer.log_context(request_id="d" * 32):
        logbuffer.bind(conversation_id="conv-1", user_id="acc-1")
        asyncio.run(_add_correlation(request))
    assert request.headers["X-Request-Id"] == "d" * 32
    assert request.headers["X-Conversation-Id"] == "conv-1"
    assert request.headers["X-Session-Id"] == "conv-1"
    assert request.headers["X-User-Id"] == "acc-1"
