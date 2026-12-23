"""Kontekst dialogu: odpowiedź na dopytanie uzupełnia oczekujące pytanie (D-104)."""

import asyncio
from typing import Literal

import pytest
from bot_core.classifier import Classification
from bot_core.config import Settings
from bot_core.conversations import Conversation
from bot_core.escalation import EscalationStore
from bot_core.knowledge import Hit, SearchResult
from bot_core.responder import Reply
from bot_core.turns import TurnDeps, TurnEvent, run_turn

FEES = "ile kosztuje wypłata z bankomatu za granicą"


class ScriptedClassifier:
    """Jak LLM bez historii: samo „karta debetowa” jest niejasne, pełne pytanie to opłaty."""

    def __init__(self) -> None:
        self.seen: list[str] = []

    def classify(self, text: str) -> Classification:
        self.seen.append(text)
        if len(text.split()) <= 3:
            return Classification(intent="unclear", route="meta", confidence=0.8)
        return Classification(
            intent="fees_question",
            route="knowledge",
            search_query=text,
            slots={"fee_topic": "atm_abroad"},
        )


class Knowledge:
    def __init__(self) -> None:
        self.queries: list[str] = []

    async def search(
        self, query: str, *, groups: list[str], top_k: int, trace_id: str
    ) -> SearchResult:
        self.queries.append(query)
        return SearchResult(status="ok", hits=[Hit("t", "Taryfa kart", "3 procent.", "§1", 1.0)])


class Answerer:
    """Dopytuje, dopóki pytanie nie wskazuje „Zero”; zapamiętuje pytania (D-106: produkt)."""

    def __init__(self) -> None:
        self.questions: list[str] = []

    def answer(self, result: SearchResult, question: str, **_: object) -> Reply:
        self.questions.append(question)
        if "Zero" not in question and "zero" not in question:
            return Reply(
                sentences=[
    """Dopytuje, dopóki pytanie nie wskazuje „Zero”; zapamiętuje pytania (D-106)."""
                ],
                knowledge_answer={"sentences": [], "sources": [], "needs_clarification": True},
            )
        return Reply(
            sentences=["To 3 procent.", "Źródło: Taryfa kart."], citations=[result.hits[0]]
        )


class Dialog:
    def __init__(self) -> None:
        self.conv = Conversation("c1", "text", "persona", None, owner_account_id="owner")
        self.classifier = ScriptedClassifier()
        self.knowledge = Knowledge()
        self.answerer = Answerer()
        self.deps = TurnDeps(
            settings=Settings(_env_file=None, environment="test", classifier_backend="stub"),
            classifier=self.classifier,
            knowledge=self.knowledge,
            escalation_store=EscalationStore(),
            answerer=self.answerer,  # type: ignore[arg-type]
        )

    def say(self, text: str) -> str:
        async def run() -> list[TurnEvent]:
            return [e async for e in run_turn(self.conv, text, self.deps)]

        events = asyncio.run(run())
        return " ".join(e.text or "" for e in events if e.kind == "sentence")


def test_short_answer_to_clarification_completes_the_pending_question() -> None:
    dialog = Dialog()

    assert "konkretnego produktu" in dialog.say(FEES)
    reply = dialog.say("konto za zero")

    assert "Nie zrozumiałem" not in reply and "Doprecyzuj" not in reply
    assert "3 procent" in reply and "Źródło:" in reply
    # Po braku dowodu opłaty idzie jeszcze drugie, stałe zapytanie („Opłata za …”).
    primary = [q for q in dialog.knowledge.queries if not q.startswith("Opłata za")]
    assert primary[-1].endswith(f"{FEES} konto za zero")
    assert dialog.conv.pending_clarification is None


def test_vague_answer_narrows_with_another_clarification_then_resolves() -> None:
    dialog = Dialog()
    dialog.say(FEES)

    assert "konkretnego produktu" in dialog.say("ta pierwsza")
    assert "3 procent" in dialog.say("konto za zero")
    # Pytanie dla modelu niesie dopytanie bota i odpowiedź klienta.
    assert FEES in dialog.answerer.questions[-1]
    assert "konto za zero" in dialog.answerer.questions[-1]


def test_a_fresh_question_is_not_merged_with_the_pending_one() -> None:
    dialog = Dialog()
    dialog.say(FEES)

    dialog.say("jaka jest opłata za wydanie karty debetowej?")

    assert dialog.classifier.seen[-1] == "jaka jest opłata za wydanie karty debetowej?"
    assert FEES not in dialog.knowledge.queries[-1]


def test_pending_clarification_is_used_once() -> None:
    dialog = Dialog()
    dialog.say(FEES)
    dialog.say("konto za zero")

    reply = dialog.say("konto za zero")

    assert "Nie zrozumiałem" in reply  # bez oczekującego pytania to znów niejasna wypowiedź


def test_acknowledgement_after_an_answer_gets_a_natural_reply_not_a_clarification() -> None:
    dialog = Dialog()
    dialog.say(FEES)
    dialog.say("konto za zero")

    reply = dialog.say("aha")

    assert "Nie zrozumiałem" not in reply and "Doprecyzuj" not in reply
    assert "pomóc w czymś jeszcze" in reply


@pytest.mark.parametrize("channel", ["text", "voice"])
def test_short_no_after_an_answer_does_not_end_the_conversation(
    channel: Literal["text", "voice"],
) -> None:
    dialog = Dialog()
    dialog.conv.channel = channel
    dialog.say(FEES)
    dialog.say("konto za zero")

    reply = dialog.say("Nie.")

    assert "pomóc w czymś jeszcze" in reply
    assert dialog.conv.ended is False


def test_acknowledgement_while_the_bot_waits_repeats_the_question_and_keeps_context() -> None:
    dialog = Dialog()
    dialog.say(FEES)

    reply = dialog.say("aha")

    assert "konkretnego produktu" in reply
    assert "Nie zrozumiałem" not in reply
    assert "3 procent" in dialog.say("konto za zero")  # kontekst przetrwał wtrącenie


def test_acknowledgement_does_not_count_as_misunderstanding() -> None:
    dialog = Dialog()
    dialog.conv.misunderstanding_count = 1

    dialog.say("ok")

    assert dialog.conv.misunderstanding_count == 0


def test_answer_the_model_cannot_classify_alone_still_continues_the_pending_question() -> None:
    """Live: „karta debetowa mastercard” → „Nie zrozumiałem”; klasyfikator nie ma historii."""

    class NoContextClassifier(ScriptedClassifier):
        def classify(self, text: str) -> Classification:
            self.seen.append(text)
            if text.startswith(FEES) and "mastercard" in text:
                return Classification(intent="unclear", route="meta", confidence=0.8)
            return super().classify(text)

    dialog = Dialog()
    dialog.classifier = NoContextClassifier()
    dialog.deps = TurnDeps(
        settings=dialog.deps.settings,
        classifier=dialog.classifier,
        knowledge=dialog.knowledge,
        escalation_store=dialog.deps.escalation_store,
        answerer=dialog.answerer,  # type: ignore[arg-type]
    )
    dialog.say(FEES)

    reply = dialog.say("karta debetowa mastercard")

    # D-106 pkt 5: odpowiedź wypełnia oczekujące pytanie (scalone pytanie idzie do wyszukiwania),
    # ale „karta debetowa mastercard” to nadal kategoria, nie produkt → dalej dopytujemy.
    assert "Nie zrozumiałem" not in reply
    assert dialog.knowledge.queries[-1].endswith(f"{FEES} karta debetowa mastercard")
    assert "konkretnego produktu" in reply and dialog.conv.product_id is None
