"""D-122: model decyzyjny (szybka ścieżka) + pełny klasyfikator dla slotów i niepewności."""

import json
from decimal import Decimal
from typing import Any

import httpx
import pytest
from bot_core.decisions import DecisionsClient
from bot_core.llm_classifier import CRITERIA, ROUTES, HybridClassifier, LLMClassifier
from bot_core.openrouter import OpenRouterClient, OpenRouterError, ProcessSpendBudget

MODEL = "google/gemini-decision-1"


def build(
    choice: str,
    confidence: float,
    *,
    status: int = 200,
    budget: ProcessSpendBudget | None = None,
) -> tuple[HybridClassifier, list[str]]:
    calls: list[str] = []

    def decide(request: httpx.Request) -> httpx.Response:
        calls.append("decisions")
        payload = json.loads(request.content)
        assert payload["model"] == MODEL and payload["provider"]["max_price"]["completion"] == 0
        if status != 200:
            return httpx.Response(status, json={})
        answer = {"type": "choice", "choice": choice, "confidence": confidence}
        return httpx.Response(200, json={"answers": {"intent": answer}, "usage": {"cost": 0.00001}})

    def full(request: httpx.Request) -> httpx.Response:
        calls.append("full")
        args: dict[str, Any] = {
            "intents": ["fees_question"],
            "confidence": 0.97,
            "slots": {"fee_topic": "atm"},
            "search_query": None,
        }
        message = {
            "tool_calls": [
                {
                    "type": "function",
                    "function": {"name": "classify_intents", "arguments": json.dumps(args)},
                }
            ]
        }
        return httpx.Response(
            200,
            json={
                "choices": [{"finish_reason": "tool_calls", "message": message}],
                "usage": {"cost": 0.0005},
            },
        )

    decider = DecisionsClient(
        "synthetic", CRITERIA, model=MODEL, transport=httpx.MockTransport(decide), budget=budget
    )
    llm = LLMClassifier(
        OpenRouterClient("synthetic", transport=httpx.MockTransport(full), budget=budget)
    )
    return HybridClassifier(decider, llm), calls


def test_catalog_matches_intents() -> None:
    assert set(CRITERIA) == set(ROUTES)


def test_confident_simple_intent_skips_full_classifier() -> None:
    hybrid, calls = build("card_lost_stolen", 0.98)
    result = hybrid.classify("Zgubiłem kartę debetową")
    assert calls == ["decisions"]
    assert (result.intent, result.route) == ("card_lost_stolen", "action")
    assert result.cost_usd == Decimal("0.00001") and not result.clarification_needed


def test_fee_question_gets_slots_from_full_classifier() -> None:
    hybrid, calls = build("fees_question", 0.99)
    result = hybrid.classify("Ile kosztuje wypłata z bankomatu?")
    assert calls == ["decisions", "full"]
    assert result.slots["fee_topic"] == "atm" and result.route == "knowledge"
    assert result.cost_usd == Decimal("0.00051")


def test_low_confidence_goes_to_full_classifier() -> None:
    hybrid, calls = build("access_blocked", 0.51)
    hybrid.classify("Jak odblokować konto?")
    assert calls == ["decisions", "full"]


def test_provider_failure_falls_back_to_full_classifier() -> None:
    hybrid, calls = build("greeting", 0.99, status=500)
    assert hybrid.classify("Cześć").intent == "fees_question"  # odpowiedź pełnego (atrapa)
    assert calls == ["decisions", "full"]


def test_unclear_asks_for_clarification() -> None:
    result = build("unclear", 0.9)[0].classify("Zablokuj kartę")
    assert result.clarification_needed and result.route == "meta"


def test_unknown_choice_is_rejected_then_full_classifier_answers() -> None:
    hybrid, calls = build("drop_tables", 1.0)
    hybrid.classify("cokolwiek")
    assert calls == ["decisions", "full"]


def test_empty_and_overlong_utterances_never_reach_provider() -> None:
    hybrid, calls = build("greeting", 1.0)
    for text in ("  ", "a" * 2001):
        with pytest.raises(OpenRouterError):
            hybrid.classify(text)
    assert calls == []


def test_spend_limit_is_enforced_for_decisions_calls() -> None:
    hybrid, calls = build("greeting", 1.0, budget=ProcessSpendBudget(Decimal("0.0000001")))
    with pytest.raises(OpenRouterError, match="spend limit"):
        hybrid.classify("Cześć")
    assert calls == []
