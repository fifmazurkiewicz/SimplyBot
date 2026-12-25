"""D-140: powtórka i źródło ostatniej odpowiedzi z zapisanych tur (rozmowa e5749ed4).

Model decyzyjny jest atrapą: testy sprawdzają, co bot mówi po rozpoznanej intencji,
nie jakość samej klasyfikacji (bez płatnych pomiarów).
"""

import asyncio
from dataclasses import replace
from typing import Any, Literal

import pytest
from bot_core.config import Settings
from bot_core.conversations import Conversation
from bot_core.escalation import EscalationStore
from bot_core.knowledge import Hit, SearchResult
from bot_core.turns import TurnDeps, TurnEvent, run_turn
from mock_bank.config import Settings as BankSettings

from .decisions_fake import fake_classifier
from .test_flows_block_card import _engine, bank_settings

__all__ = ["bank_settings"]  # fixture pytest

TITLE = "Taryfa opłat i prowizji dla klientów indywidualnych banku"
URL = "https://bank.example/taryfa.pdf"


class Knowledge:
    def __init__(self, url: str | None = URL) -> None:
        self.queries: list[str] = []
        self.url = url
        self.hits = True

    async def search(self, query: str, **kwargs: Any) -> SearchResult:
        self.queries.append(query)
        if not self.hits:
            return SearchResult(status="no_evidence")
        hit = Hit("d1", TITLE, "Przelew SEPA kosztuje 5 zł. Dalej.", "s. 2", 1.0, url=self.url)
        return SearchResult(status="ok", hits=[hit])


class Talk:
    def __init__(
        self,
        channel: Literal["text", "voice"] = "voice",
        *,
        recall_confidence: float = 0.95,
        knowledge: Knowledge | None = None,
    ) -> None:
        def rule(current: str, history: str) -> tuple[str, float]:
            low = current.lower()
            if "sepa" in low:
                return "banking_general", 0.95
            if any(w in low for w in ("skąd", "źródło", "dokumentu")):
                return "source_request", recall_confidence
            return "repeat", recall_confidence

        self.knowledge = knowledge or Knowledge()
        self.conv = Conversation("c1", channel, "persona", None, owner_account_id="owner")
        self.deps = TurnDeps(
            settings=Settings(_env_file=None, environment="test", classifier_backend="stub"),
            classifier=fake_classifier(rule),
            knowledge=self.knowledge,
            escalation_store=EscalationStore(),
        )

    def turn(self, text: str) -> tuple[str, list[TurnEvent]]:
        async def run() -> list[TurnEvent]:
            return [event async for event in run_turn(self.conv, text, self.deps)]

        events = asyncio.run(run())
        return " ".join(e.text or "" for e in events if e.kind == "sentence"), events


@pytest.mark.parametrize(
    "ask",
    [
        "Powtórz raz jeszcze.",
        "co powiedziałeś?",
        "powtórz",
        "możesz powtórzyć?",
        "jeszcze raz",
        "nie usłyszałem",
        "nie zrozumiałem, powtórz",
        "powtórz wolniej",
        "możesz to powtórzyć?",
        "słucham?",
        "co?",
    ],
)
@pytest.mark.parametrize("confidence", [0.95, 0.4])
def test_repeat_says_last_answer_again_without_searching(ask: str, confidence: float) -> None:
    talk = Talk(recall_confidence=confidence)
    answer, _ = talk.turn("Ile kosztuje przelew SEPA?")

    for _ in range(2):  # druga powtórka nie narasta w „Jasne, powtarzam: Jasne, powtarzam”
        said, events = talk.turn(ask)
        assert said == f"Jasne, powtarzam: {answer}"
        assert [e.kind for e in events] == ["sentence", "sentence", "final"]
        assert [c.title for c in events[-1].citations] == [TITLE]
    assert len(talk.knowledge.queries) == 1


def test_small_talk_and_technical_problem_are_not_what_gets_repeated() -> None:
    talk = Talk()
    answer, _ = talk.turn("Ile kosztuje przelew SEPA?")
    talk.turn("aha")
    talk.conv.add_stored_turn(
        "bot", "Przepraszam, mam problem.", knowledge_answer={"failure_reason": "timeout"}
    )

    assert talk.turn("powtórz")[0] == f"Jasne, powtarzam: {answer}"


def test_repeat_and_source_before_any_answer() -> None:
    talk = Talk()

    assert talk.turn("powtórz")[0] == "Co mam powtórzyć?"
    assert talk.turn("skąd to wiesz?")[0].startswith("Nie podałem jeszcze odpowiedzi")
    assert talk.knowledge.queries == []


@pytest.mark.parametrize(
    "ask", ["jakie było źródło odpowiedzi?", "skąd to wiesz?", "z jakiego dokumentu?"]
)
def test_source_of_last_answer_in_voice_has_short_name_and_no_url(ask: str) -> None:
    talk = Talk()
    talk.turn("Ile kosztuje przelew SEPA?")
    talk.turn("powtórz")

    said, events = talk.turn(ask)

    assert said == "Ostatnia odpowiedź pochodzi z dokumentu: Taryfa opłat i prowizji dla klientów."
    assert [c.url for c in events[-1].citations] == [URL]
    assert len(talk.knowledge.queries) == 1
    assert talk.turn("powtórz")[0].startswith("Jasne, powtarzam: Przelew SEPA")


def test_source_in_chat_links_the_document() -> None:
    talk = Talk("text")
    talk.turn("Ile kosztuje przelew SEPA?")

    assert talk.turn("skąd to wiesz?")[0].endswith(f"dokumentu: [{TITLE}]({URL}).")


def test_source_of_answer_without_documents_is_stated() -> None:
    knowledge = Knowledge()
    knowledge.hits = False
    talk = Talk(knowledge=knowledge)
    talk.turn("Ile kosztuje przelew SEPA?")

    assert (
        talk.turn("skąd to wiesz?")[0] == "Moja ostatnia odpowiedź nie miała źródła w dokumentach."
    )


def test_repeat_with_new_content_is_a_new_question() -> None:
    talk = Talk()
    talk.turn("Ile kosztuje przelew SEPA?")

    said, _ = talk.turn("powtórz, ile kosztuje przelew SEPA")

    assert "powtarzam" not in said
    assert len(talk.knowledge.queries) == 2


def test_long_unsure_repeat_is_not_treated_as_repeat() -> None:
    talk = Talk(recall_confidence=0.4)

    said, _ = talk.turn("powtórz mi proszę ile wynosi opłata za kartę")

    assert "powtórzyć" not in said and "powtarzam" not in said
    assert len(talk.knowledge.queries) == 1


def test_repeat_of_transfer_check_keeps_waiting_for_yes() -> None:
    talk = Talk()
    talk.conv.voice_fee_correction = "Ile kosztuje przelew?"

    assert talk.turn("co?")[0] == "Jasne, powtarzam: Czy chodziło o przelew?"
    assert talk.conv.voice_fee_correction == "Ile kosztuje przelew?"


def test_repeat_during_block_card_flow_does_not_answer_the_consent(
    bank_settings: BankSettings,
) -> None:
    async def run() -> None:
        engine, http = await _engine(bank_settings)
        async with http:
            talk = Talk()
            talk.conv.persona_id = "pers_marek"
            talk.deps = replace(talk.deps, flow_engine=engine)
            start = await engine.start_flow("card_lost_stolen", talk.conv)
            question = " ".join(start.sentences)
            talk.conv.add_stored_turn("bot", question, intent="card_lost_stolen")
            before = engine.store.get(talk.conv.conversation_id)

            events = [e async for e in run_turn(talk.conv, "powtórz", talk.deps)]

            said = " ".join(e.text or "" for e in events if e.kind == "sentence")
            assert said == f"Jasne, powtarzam: {question}"
            assert engine.store.get(talk.conv.conversation_id) == before

    asyncio.run(run())
