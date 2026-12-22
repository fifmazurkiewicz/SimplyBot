"""CORE-09 anger signal joins the real classifier contract (docs/intents.md)."""

import pytest

from .decisions_fake import classified


@pytest.mark.parametrize(
    ("intent", "text", "confidence", "expected_intent", "route"),
    [
        ("caller_anger", "Jestem wściekły, to skandal", 0.95, "caller_anger", "escalation"),
        ("caller_anger", "Jestem wściekły", 0.5, "unclear", "meta"),
        ("balance_check", "Jestem zdenerwowany, proszę o saldo", 0.95, "balance_check", "action"),
        ("human_agent", "Jestem wściekły, chcę konsultanta", 0.95, "human_agent", "escalation"),
    ],
)
def test_anger_catalog_supports_local_routes_and_confidence(
    intent: str, text: str, confidence: float, expected_intent: str, route: str
) -> None:
    result = classified(text, intent, confidence)
    assert (result.intent, result.route) == (expected_intent, route)
    assert result.clarification_needed is (confidence < 0.75)
