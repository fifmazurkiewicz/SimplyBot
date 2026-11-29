"""Sygnały eskalacji z katalogu intencji (bez heurystyk tekstowych)."""

from __future__ import annotations

from dataclasses import dataclass

from bot_core.classifier import Classification

# Natychmiastowa eskalacja bez narzędzi bankowych (CORE-09; A-26 → MB-02).
FRAUD_INTENTS = frozenset({"fraud_report", "suspicious_transaction"})
ANGER_INTENTS = frozenset({"caller_anger"})
# Max 2 dopytania przy unclear, potem eskalacja (SC-05).
MAX_MISUNDERSTANDINGS = 2


@dataclass(frozen=True)
class EscalationSignal:
    reason: str


def detect_escalation(
    classification: Classification, *, misunderstanding_count: int
) -> EscalationSignal | None:
    """Zwraca sygnał eskalacji albo None (w tym: unclear poniżej limitu)."""
    intent = classification.intent
    if intent in FRAUD_INTENTS:
        return EscalationSignal(reason=intent)
    if intent in ANGER_INTENTS:
        return EscalationSignal(reason=intent)
    if classification.route == "escalation":
        return EscalationSignal(reason=intent)
    if (
        intent == "unclear"
        and len(classification.intents) <= 1
        and misunderstanding_count >= MAX_MISUNDERSTANDINGS
    ):
        return EscalationSignal(reason="misunderstanding")
    return None


def is_hard_interrupt(classification: Classification) -> bool:
    """Sygnały, które przerywają aktywny flow bez classify→continue."""
    if classification.intent in FRAUD_INTENTS or classification.intent in ANGER_INTENTS:
        return True
    return classification.route == "escalation"
