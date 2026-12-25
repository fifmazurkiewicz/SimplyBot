"""Stub klasyfikatora intencji (S0). CORE-02 (S1) podmienia go za tym samym interfejsem."""

import re
from contextvars import ContextVar
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal, Protocol

classifier_history: ContextVar[str] = ContextVar("classifier_history", default="")

Route = Literal["action", "knowledge", "meta", "escalation"]


@dataclass(frozen=True)
class Classification:
    intent: str
    route: Route
    search_query: str | None = None
    intents: tuple[str, ...] = ()
    confidence: float = 1.0
    slots: dict[str, str | int] = field(default_factory=dict)
    clarification_needed: bool = False
    cost_usd: Decimal | None = None
    # Ślad Debug: błąd/timeout modelu to nie niska pewność (obie drogi mogą iść do wiedzy).
    failure: str | None = None
    low_confidence: bool = False


class IntentClassifier(Protocol):
    def classify(self, text: str) -> Classification: ...


# Stub: przy kilku formułach meta wygrywa pierwsza z listy (pożegnanie). Wiele intencji
# merytorycznych w jednej wypowiedzi (D-90: lista, bot pyta, od czego zacząć) — CORE-02/06 w S1.
_META_PHRASES: list[tuple[str, tuple[str, ...]]] = [
    ("goodbye", ("do widzenia", "to wszystko", "żegnam", "na razie")),
    ("thanks", ("dziękuję", "dzięki", "dziekuje")),
    ("greeting", ("dzień dobry", "dobry wieczór", "cześć", "witam")),
    ("connection_check", ("halo", "słychać mnie")),
]
# Słowa, które same nie niosą prośby („dziękuję bardzo”, „no to do widzenia”).
_POLITE_FILLERS = frozenset({"bardzo", "serdecznie", "pani", "panu", "państwu", "no", "to", "ok"})
_WORD = re.compile(r"\w+")


class StubClassifier:
    """Sama formuła grzecznościowa (całe słowa) → `meta`; wszystko inne → `knowledge`."""

    def classify(self, text: str) -> Classification:
        words = _WORD.findall(text.lower())
        found: list[str] = []
        for intent, phrases in _META_PHRASES:
            for phrase in phrases:
                if _remove_phrase(words, phrase.split()):
                    found.append(intent)
        if found and all(w in _POLITE_FILLERS for w in words):
            return Classification(intent=found[0], route="meta")
        return Classification(intent="unclassified", route="knowledge", search_query=text.strip())


def _remove_phrase(words: list[str], phrase: list[str]) -> bool:
    """Usuwa całe wystąpienia frazy (po granicach słów); zwraca, czy coś usunięto."""
    removed = False
    i = 0
    while i <= len(words) - len(phrase):
        if words[i : i + len(phrase)] == phrase:
            del words[i : i + len(phrase)]
            removed = True
        else:
            i += 1
    return removed
