"""D-132: model decyzyjny to jedyny klasyfikator; błąd i niepewność → dopytanie."""

import json
from decimal import Decimal
from typing import Any

import httpx
import pytest
from bot_core.config import Settings
from bot_core.decisions import DecisionsClient
from bot_core.intent_classifier import (
    CRITERIA,
    ROUTES,
    DecisionsClassifier,
    create_classifier,
    local_slots,
)
from bot_core.openrouter import OpenRouterError, ProcessSpendBudget

from .decisions_fake import classified, decision


def build(
    handler: Any, *, budget: ProcessSpendBudget | None = None, key: str = "synthetic-key"
) -> tuple[DecisionsClassifier, list[httpx.Request]]:
    calls: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        response: httpx.Response = handler(request)
        return response

    client = DecisionsClient(key, CRITERIA, transport=httpx.MockTransport(handle), budget=budget)
    return DecisionsClassifier(client), calls


def test_catalog_matches_intents() -> None:
    assert set(CRITERIA) == set(ROUTES)


def test_only_the_decision_model_is_called() -> None:
    classifier, calls = build(lambda r: decision("fees_question", 0.99))
    result = classifier.classify("Ile kosztuje wypłata z bankomatu?")
    assert [str(c.url).rsplit("/", 1)[-1] for c in calls] == ["decisions"]
    assert json.loads(calls[0].content)["model"] == "google/gemini-decision-1"
    assert (result.intent, result.route) == ("fees_question", "knowledge")
    assert result.slots == {"fee_topic": "atm"}
    assert result.search_query is None  # zapytanie powstaje z pytania klienta (D-110)
    assert result.cost_usd == Decimal("0.001") and not result.clarification_needed


def test_full_classifier_is_gone_from_the_factory(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "synthetic-key")
    monkeypatch.setenv("BOT_CORE_CLASSIFIER_BACKEND", "openrouter")
    # Zostawiona w .env zmienna sprzed D-132 nie może przywrócić modelu czatu.
    monkeypatch.setenv("BOT_CORE_CLASSIFIER_MODEL", "google/gemini-3.8-flash")
    assert type(create_classifier(Settings(_env_file=None))) is DecisionsClassifier


@pytest.mark.parametrize(("confidence", "route"), [(0.749, "meta"), (0.75, "action")])
def test_confidence_threshold_is_inclusive(confidence: float, route: str) -> None:
    result = classified("Zgubiłem kartę", "card_lost_stolen", confidence)
    assert result.route == route
    assert result.clarification_needed is (route == "meta")


def test_unclear_asks_for_clarification() -> None:
    result = classified("Zablokuj kartę", "unclear", 0.9)
    assert result.clarification_needed and result.route == "meta"


@pytest.mark.parametrize(
    "handler",
    [
        lambda r: httpx.Response(500, text="private input and synthetic-key"),
        lambda r: httpx.Response(429, json={}),
        lambda r: httpx.Response(200, text="not json"),
        lambda r: httpx.Response(200, json={"usage": {"cost": 0.001}}),
        lambda r: decision("drop_tables", 1.0),
        lambda r: decision("greeting", 7.0),
    ],
)
def test_provider_failure_asks_again_without_retry_or_second_model(
    handler: Any, caplog: pytest.LogCaptureFixture
) -> None:
    classifier, calls = build(handler)
    result = classifier.classify("private input")
    assert (result.intent, result.route) == ("unclear", "meta")
    assert result.clarification_needed and result.confidence == 0
    assert len(calls) == 1
    assert "private input" not in caplog.text and "synthetic-key" not in caplog.text


@pytest.mark.parametrize("status", [401, 402, 403])
def test_rejected_account_is_a_technical_error_not_a_misunderstanding(status: int) -> None:
    classifier, calls = build(lambda r: httpx.Response(status, text="synthetic-key"))
    with pytest.raises(OpenRouterError, match=f"HTTP {status}") as error:
        classifier.classify("Cześć")
    assert "synthetic-key" not in str(error.value) and len(calls) == 1


def test_timeout_asks_again_and_is_not_retried() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("private text", request=request)

    classifier, calls = build(handler)
    assert classifier.classify("private text").clarification_needed
    assert len(calls) == 1


def test_missing_key_is_a_technical_error_not_a_misunderstanding() -> None:
    classifier, calls = build(lambda r: decision("greeting"), key="")
    with pytest.raises(OpenRouterError, match="missing API key"):
        classifier.classify("Cześć")
    assert calls == []


def test_spend_limit_is_enforced_before_the_network() -> None:
    classifier, calls = build(
        lambda r: decision("greeting"), budget=ProcessSpendBudget(Decimal("0.0000001"))
    )
    with pytest.raises(OpenRouterError, match="spend limit"):
        classifier.classify("Cześć")
    assert calls == []


def test_empty_and_overlong_utterances_never_reach_provider() -> None:
    classifier, calls = build(lambda r: decision("greeting"))
    for text in ("  ", "a" * 2001):
        with pytest.raises(OpenRouterError):
            classifier.classify(text)
    assert calls == []


def test_pii_is_redacted_on_the_wire() -> None:
    classifier, calls = build(lambda r: decision("card_lost_stolen"))
    classifier.classify(
        "PESEL 44051401359 karta 4111 1111 1111 1111 email test@example.test tel +48 555 123 456"
    )
    wire = json.loads(calls[0].content)["state"]
    for private in ("44051401359", "4111 1111", "test@example.test", "555 123 456"):
        assert private not in wire


@pytest.mark.parametrize(
    ("text", "topic"),
    [
        ("Ile kosztuje wypłata kartą z bankomatu za granicą?", "atm"),
        ("Wypłata BLIKiem z bankomatu", "atm"),
        ("Wypłata BLIKiem w bankomacie, ile to kosztuje?", "atm"),
        ("Ile kosztuje sprawdzenie salda w bankomacie?", "atm"),
        ("ile za wybieranie pieniędzy za granicą", "atm"),
        ("Ile kosztuje wpłata gotówki?", None),
        ("Ile kosztuje zlecenie stałe z konta?", None),
        ("Ile kosztuje zamknięcie konta?", None),
        ("A jak zrobię dwa takie wypłaty?", "atm"),
        ("ile płacę za wydanie nowej karty", "card_replacement"),
        ("a ile kosztuje duplikat karty", "card_replacement"),
        ("Ile kosztuje przelew na telefon BLIK?", "transfer"),
        ("Ile kosztuje prowadzenie konta?", "account"),
        ("ile kosztuje konto dla młodych", "account"),
        ("ile za kartę", "card"),
        ("ile za przewalutowanie w Koncie za Zero", None),
        ("Ile to kosztuje?", None),
    ],
)
def test_fee_activity_is_read_from_the_utterance(text: str, topic: str | None) -> None:
    assert local_slots("fees_question", text).get("fee_topic") == topic


def test_fee_signals_are_not_added_to_other_intents() -> None:
    assert local_slots("card_lost_stolen", "Zgubiłem kartę do konta") == {}
