"""D-47/D-81: shadow decision must never control or delay the conversation."""

import json
import logging
import threading
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import httpx
import pytest
from bot_core.classifier import Classification, StubClassifier
from bot_core.config import Settings
from bot_core.drex import DrexClient, ShadowClassifier
from bot_core.llm_classifier import LLMClassifier, create_classifier
from bot_core.openrouter import OpenRouterClient, OpenRouterError, ProcessSpendBudget

from .test_bot_core_classifier import arguments, tool_response

CRITERIA = {"greeting": "Powitanie", "card_lost_stolen": "Zgubiona karta"}
LLM = Classification("card_lost_stolen", "action", confidence=0.9, slots={"card_last4": "0042"})


def response(**changes: Any) -> dict[str, Any]:
    return {
        "answers": {"intent": {"type": "choice", "choice": "greeting", "confidence": 0.8}},
        "usage": {"cost": 0.00001},
        **changes,
    }


def client(handler: Any, budget: Any = None) -> DrexClient:
    return DrexClient(
        "synthetic-key", CRITERIA, transport=httpx.MockTransport(handler), budget=budget
    )


class FixedLLM:
    def classify(self, text: str) -> Classification:
        return LLM


class LogSignal(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.done = threading.Event()
        self.condition = threading.Condition()
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        with self.condition:
            self.records.append(record)
            self.done.set()
            self.condition.notify_all()

    def wait_count(self, count: int) -> bool:
        with self.condition:
            return self.condition.wait_for(lambda: len(self.records) >= count, timeout=3)


@pytest.fixture
def logs() -> Iterator[LogSignal]:
    handler = LogSignal()
    logger = logging.getLogger("bot_core.drex")
    previous = logger.level
    logger.setLevel(logging.INFO)
    logger.addHandler(handler)
    yield handler
    logger.removeHandler(handler)
    logger.setLevel(previous)


def test_drex_choice_contract_redacts_input_and_uses_budget() -> None:
    budget = ProcessSpendBudget(Decimal("0.001"))
    seen = []

    def handle(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen.append(body)
        assert str(request.url) == "https://openrouter.ai/api/alpha/decisions"
        assert body["model"] == "nace-ai/drex-max"
        assert body["questions"]["intent"]["type"] == "choice"
        assert body["questions"]["intent"]["criteria"] == CRITERIA
        assert "4111" not in body["state"]
        return httpx.Response(200, json=response())

    result = client(handle, budget).decide("Karta 4111 1111 1111 1111")
    assert result == ("greeting", 0.8)
    assert len(seen) == 1


def test_llm_returns_before_drex_and_late_log_contains_both_decisions(logs: LogSignal) -> None:
    started, release = threading.Event(), threading.Event()

    def handle(request: httpx.Request) -> httpx.Response:
        started.set()
        assert release.wait(3)
        return httpx.Response(200, json=response())

    shadow = ShadowClassifier(FixedLLM(), client(handle))
    try:
        assert shadow.classify("Zgubiłem kartę") == LLM
        assert started.wait(1)
        assert not logs.done.is_set()
    finally:
        release.set()
    assert logs.done.wait(3)
    record = logs.records[-1]
    assert record.llm_intent == "card_lost_stolen"  # type: ignore[attr-defined]
    assert record.drex_intent == "greeting"  # type: ignore[attr-defined]
    assert record.llm_confidence == 0.9  # type: ignore[attr-defined]
    assert record.drex_confidence == 0.8  # type: ignore[attr-defined]
    assert "card_lost_stolen" in record.getMessage() and "greeting" in record.getMessage()


@pytest.mark.parametrize("failure", ["timeout", "http", "invalid", "missing_usage"])
def test_drex_failure_never_changes_llm_or_leaks_provider_body(
    failure: str, logs: LogSignal
) -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        if failure == "timeout":
            raise httpx.ReadTimeout("private-provider-body")
        if failure == "http":
            return httpx.Response(500, text="private-provider-body")
        if failure == "invalid":
            return httpx.Response(
                200,
                json=response(
                    answers={
                        "intent": {
                            "type": "choice",
                            "choice": "private-provider-body",
                            "confidence": 0.8,
                        }
                    }
                ),
            )
        return httpx.Response(200, json=response(usage={}))

    assert ShadowClassifier(FixedLLM(), client(handle)).classify("Dane prywatne") == LLM
    assert logs.done.wait(3)
    record = logs.records[-1]
    assert record.drex_status == "unavailable"  # type: ignore[attr-defined]
    assert "private-provider-body" not in str(record.__dict__)
    assert "Dane prywatne" not in str(record.__dict__)


def test_exhausted_budget_prevents_drex_request() -> None:
    def forbidden(request: httpx.Request) -> httpx.Response:
        pytest.fail("budget must prevent the HTTP request")

    with pytest.raises(OpenRouterError):
        client(forbidden, ProcessSpendBudget(Decimal("0.000000001"))).decide("Cześć")


def test_shadow_saturation_skips_extra_work_without_blocking_llm(logs: LogSignal) -> None:
    started, release = threading.Event(), threading.Event()

    def handle(request: httpx.Request) -> httpx.Response:
        started.set()
        assert release.wait(3)
        return httpx.Response(200, json=response())

    shadow = ShadowClassifier(FixedLLM(), client(handle), max_pending=1)
    try:
        assert shadow.classify("pierwsza") == LLM
        assert started.wait(1)
        assert shadow.classify("druga") == LLM
        assert logs.done.wait(1)
        assert logs.records[-1].drex_status == "busy"  # type: ignore[attr-defined]
    finally:
        release.set()
    assert logs.wait_count(2)


def test_factory_wires_shadow_for_openrouter_and_keeps_stub_offline(logs: LogSignal) -> None:
    settings = Settings(_env_file=None, environment="test", OPENROUTER_API_KEY="synthetic-key")
    shadow = create_classifier(settings)
    assert isinstance(shadow, ShadowClassifier)
    assert isinstance(shadow.llm, LLMClassifier)

    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/alpha/decisions":
            body = json.loads(request.content)
            assert "fraud_report" in body["questions"]["intent"]["criteria"]
            return httpx.Response(200, json=response())
        return httpx.Response(200, json=tool_response(arguments()))

    transport = httpx.MockTransport(handle)
    shadow.llm.client.transport = transport
    shadow.drex.transport = transport
    assert shadow.classify("Zgubiłem kartę 0042").intent == "card_lost_stolen"
    assert logs.done.wait(3)
    assert logs.records[-1].drex_intent == "greeting"  # type: ignore[attr-defined]
    stub = create_classifier(Settings(_env_file=None, classifier_backend="stub"))
    assert isinstance(stub, StubClassifier)


def test_llm_error_is_preserved_without_spending_on_shadow(logs: LogSignal) -> None:
    class BrokenLLM:
        def classify(self, text: str) -> Classification:
            raise OpenRouterError("LLM unavailable")

    def forbidden(request: httpx.Request) -> httpx.Response:
        pytest.fail("failed LLM must not spend on shadow")

    shadow = ShadowClassifier(BrokenLLM(), client(forbidden))
    with pytest.raises(OpenRouterError, match="LLM unavailable"):
        shadow.classify("Cześć")
    assert logs.records == []


def test_last_available_budget_goes_to_llm_not_shadow(logs: LogSignal) -> None:
    class OneRequestBudget:
        reserved = False

        def reserve(self, amount: Decimal) -> None:
            if self.reserved:
                raise OpenRouterError("spend limit exceeded")
            self.reserved = True

        def settle(self, cost: Decimal) -> None:
            pass

    budget = OneRequestBudget()
    seen: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        return httpx.Response(200, json=tool_response(arguments()))

    llm = LLMClassifier(
        OpenRouterClient("synthetic-key", transport=httpx.MockTransport(handle), budget=budget)
    )
    shadow = ShadowClassifier(llm, client(handle, budget))
    assert shadow.classify("Zgubiłem kartę 0042").intent == "card_lost_stolen"
    assert logs.done.wait(3)
    assert seen == ["/api/v1/chat/completions"]
    assert logs.records[-1].drex_status == "unavailable"  # type: ignore[attr-defined]


@pytest.mark.parametrize("confidence", [True, -0.1, 1.1, "0.9", None])
def test_malformed_confidence_is_rejected(confidence: Any) -> None:
    body = response(
        answers={"intent": {"type": "choice", "choice": "greeting", "confidence": confidence}}
    )
    with pytest.raises(OpenRouterError):
        client(lambda request: httpx.Response(200, json=body)).decide("Cześć")


def test_missing_usage_keeps_reservation_and_prevents_more_spend() -> None:
    class RecordingBudget:
        reserved: Decimal = Decimal(0)
        settled = False

        def reserve(self, amount: Decimal) -> None:
            if self.reserved:
                raise OpenRouterError("held reservation")
            self.reserved = amount

        def settle(self, cost: Decimal) -> None:
            self.settled = True

    budget = RecordingBudget()
    requests = []

    def handle(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        assert budget.reserved > 0
        return httpx.Response(200, json=response(usage={}))

    drex = client(handle, budget)
    with pytest.raises(OpenRouterError):
        drex.decide("Cześć")
    with pytest.raises(OpenRouterError):
        drex.decide("Cześć")
    assert len(requests) == 1
    assert not budget.settled


def _timeout(request: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("slow", request=request)


def test_openrouter_timeout_does_not_shrink_the_daily_spend_limit() -> None:
    budget = ProcessSpendBudget(Decimal("1"))
    llm = OpenRouterClient("fake", budget=budget, transport=httpx.MockTransport(_timeout))
    for _ in range(50):  # bez zwolnienia rezerwacje by się kumulowały i zablokowały limit
        with pytest.raises(OpenRouterError, match="request failed"):
            LLMClassifier(llm).classify("hej")
    assert budget._held == 0 and budget._spent == 0
    ok = OpenRouterClient(
        "fake",
        budget=budget,
        transport=httpx.MockTransport(
            lambda r: httpx.Response(200, json=tool_response(arguments()))
        ),
    )
    LLMClassifier(ok).classify("hej")  # dzienny limit nadal dostępny


def test_drex_timeout_and_http_error_release_the_reservation() -> None:
    budget = ProcessSpendBudget(Decimal("1"))
    for handler in (_timeout, lambda r: httpx.Response(502)):
        for _ in range(20):
            with pytest.raises(OpenRouterError):
                client(handler, budget).decide("hej")
    assert budget._held == 0 and budget._spent == 0


def test_response_without_cost_keeps_the_reservation() -> None:
    budget = ProcessSpendBudget(Decimal("1"))
    ok = client(lambda r: httpx.Response(200, json=response(usage={})), budget)
    with pytest.raises(OpenRouterError):
        ok.decide("hej")
    assert budget._held > 0
