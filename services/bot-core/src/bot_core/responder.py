"""Zdania odpowiedzi z szablonów (S0, bez LLM; CORE-08 w S1). Bez markdown — gotowe do TTS."""

import re
from dataclasses import dataclass, field

from bot_core.knowledge import Hit, SearchResult

GREETING = "Dzień dobry, tu SimplyBot. W czym mogę pomóc?"
FILLER = "Chwileczkę, sprawdzam."

_META = {
    "greeting": (["Dzień dobry. W czym mogę pomóc?"], False),
    "thanks": (["Proszę bardzo. Czy mogę pomóc w czymś jeszcze?"], False),
    "goodbye": (["Dziękuję za rozmowę. Do widzenia."], True),
}
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class Reply:
    sentences: list[str]
    citations: list[Hit] = field(default_factory=list)
    end_conversation: bool = False


def meta(intent: str) -> Reply:
    sentences, end = _META.get(intent, (["W czym mogę pomóc?"], False))
    return Reply(sentences=sentences, end_conversation=end)


def from_knowledge(result: SearchResult) -> Reply:
    if result.status == "unavailable":
        return unavailable()
    if not result.hits:
        return Reply(
            sentences=[
                "Nie mam tej informacji w dokumentach banku.",
                "Mogę przekazać sprawę konsultantowi.",
            ]
        )
    top = result.hits[0]
    first_sentence = _SENTENCE_END.split(top.text.strip(), maxsplit=1)[0]
    return Reply(sentences=[first_sentence, f"Źródło: {top.title}."], citations=[top])


def unavailable() -> Reply:
    return Reply(
        sentences=["Przepraszam, nie mogę teraz tego sprawdzić.", "Spróbuj proszę za chwilę."]
    )


def technical_problem() -> Reply:
    return Reply(sentences=["Przepraszam, mam problem techniczny.", "Spróbuj proszę za chwilę."])


def clarify_search() -> Reply:
    """REV-02: brak `search_query` — dopytanie, bez wysyłki do KnowledgeClient."""
    return Reply(
        sentences=[
            "Nie jestem pewien, o co dokładnie pytasz.",
            "Możesz proszę doprecyzować pytanie?",
        ]
    )


def clarify_unclear() -> Reply:
    """CORE-09 / SC-05: lokalne dopytanie przy intent=unclear (max 2×)."""
    return Reply(
        sentences=[
            "Nie dosłyszałem dokładnie.",
            "Możesz proszę powtórzyć, o jaką sprawę chodzi?",
        ]
    )


def escalation(intent: str) -> Reply:
    """Bezpieczna odpowiedź eskalacyjna (D-84); bez Raggera. Zapis → CORE-09."""
    _ = intent  # powód trafia do final.escalation_reason w routerze
    return Reply(
        sentences=[
            "Przekazuję sprawę konsultantowi.",
            "Kończę rozmowę — ktoś z zespołu się z Tobą skontaktuje.",
        ],
        end_conversation=True,
    )
