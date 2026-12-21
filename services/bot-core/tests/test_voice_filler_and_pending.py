"""Rozmowa głosowa właściciela (2026-12-12): wypełniacz tylko przy wiedzy, lista po błędzie STT.

Oczekiwania z rozmowy właściciela i D-111/D-112: „Chwileczkę, sprawdzam” obiecuje wyszukiwanie,
więc nie pada przy odpowiedziach lokalnych (out_of_scope, meta); a niezrozumiana odpowiedź na
dopytanie o produkt (np. „Ponad 200” zamiast nazwy konta) daje krótką listę, nie „powtórz”.
"""

import asyncio
import json
import time
from typing import Any, Literal

import httpx
from bot_core import responder
from bot_core.config import Settings
from bot_core.conversations import Conversation
from bot_core.escalation import EscalationStore
from bot_core.knowledge import SearchResult
from bot_core.llm_classifier import LLMClassifier
from bot_core.openrouter import OpenRouterClient
from bot_core.turns import TurnDeps, TurnEvent, run_turn

from .test_bot_core_classifier import arguments, tool_response
from .test_knowledge_first_followups import Knowledge, answerer

TABLE: dict[str, tuple[list[str], dict[str, str]]] = {
    "przelew zagraniczny": (["fees_question"], {}),
    "bankomat": (["fees_question"], {"fee_topic": "atm"}),
    "studiuję": (["out_of_scope"], {}),
    "ponad 200": (["unclear"], {}),
}


def slow_classifier(delay_s: float) -> LLMClassifier:
    def handle(request: httpx.Request) -> httpx.Response:
        time.sleep(delay_s)  # dłużej niż filler_after_s, krócej niż „spóźniona” klasyfikacja
        content = json.loads(request.content)["messages"][-1]["content"]
        text = content.rsplit("Ostatnia wypowiedź klienta:\n", 1)[-1].lower()  # bez historii
        intents, slots = next(v for k, v in TABLE.items() if k in text)
        args = arguments(intents=intents, slots=slots, confidence=0.95)
        return httpx.Response(200, json=tool_response(args))

    return LLMClassifier(OpenRouterClient("synthetic", transport=httpx.MockTransport(handle)))


class SlowKnowledge(Knowledge):
    async def search(self, query: str, **kwargs: Any) -> SearchResult:
        await asyncio.sleep(0.2)  # Ragger odpowiada wolniej niż filler_after_s
        return await super().search(query, **kwargs)


class Call:
    def __init__(
        self,
        channel: Literal["text", "voice"] = "voice",
        knowledge: Knowledge | None = None,
        *,
        classifier_delay_s: float = 0.1,
    ) -> None:
        self.conv = Conversation("c1", channel, "persona", None, owner_account_id="owner")
        self.deps = TurnDeps(
            settings=Settings(
                _env_file=None, environment="test", classifier_backend="stub", filler_after_s=0.05
            ),
            classifier=slow_classifier(classifier_delay_s),
            knowledge=knowledge or Knowledge(),
            escalation_store=EscalationStore(),
            answerer=answerer([]),
        )

    def events(self, text: str) -> list[TurnEvent]:
        async def run() -> list[TurnEvent]:
            return [event async for event in run_turn(self.conv, text, self.deps)]

        return asyncio.run(run())

    def turn(self, text: str) -> tuple[list[str], str]:
        events = self.events(text)
        spoken = " ".join(e.text or "" for e in events if e.kind == "sentence")
        return [e.kind for e in events], spoken


def test_out_of_scope_answer_has_no_filler_even_when_classification_is_slow() -> None:
    kinds, spoken = Call().turn("I lekko studiuję prace zagraniczne.")
    assert "filler" not in kinds
    assert spoken  # klient dostaje odpowiedź, tylko bez fałszywej obietnicy wyszukiwania


def test_knowledge_lookup_still_gets_the_filler_before_the_answer() -> None:
    kinds, _ = Call(knowledge=SlowKnowledge()).turn(
        "Ile kosztuje wypłata z bankomatu w Konto za Zero?"
    )
    assert kinds[0] == "filler" and kinds[-1] == "final"


def test_voice_fillers_never_repeat_consecutively_in_one_conversation() -> None:
    call = Call(knowledge=SlowKnowledge())
    fillers = [
        next(
            event.text
            for event in call.events("Ile kosztuje wypłata z bankomatu w Konto za Zero?")
            if event.kind == "filler"
        )
        for _ in range(6)
    ]
    assert all(current != previous for previous, current in zip(fillers, fillers[1:], strict=False))


def test_voice_filler_is_selected_from_the_approved_pool() -> None:
    events = Call(knowledge=SlowKnowledge()).events(
        "Ile kosztuje wypłata z bankomatu w Konto za Zero?"
    )
    filler = next(event.text for event in events if event.kind == "filler")
    assert filler in responder.VOICE_FILLERS


def test_fast_voice_answer_has_no_filler() -> None:
    events = Call(classifier_delay_s=0.001).events(
        "Ile kosztuje wypłata z bankomatu w Konto za Zero?"
    )
    assert "filler" not in [event.kind for event in events]


def test_misheard_answer_to_product_question_gets_a_short_list_on_voice() -> None:
    call = Call()
    call.turn("Ile kosztuje przelew zagraniczny?")  # bot dopytuje o produkt
    assert call.conv.pending_clarification is not None
    _, spoken = call.turn("Ponad 200.")
    assert "Nie dosłyszałem, o który produkt chodzi." in spoken
    assert "W ofercie są między innymi" in spoken and "Którego z nich" in spoken
    assert "Możesz proszę powtórzyć" not in spoken


def test_misheard_answer_without_pending_question_keeps_generic_repeat_request() -> None:
    _, spoken = Call().turn("Ponad 200.")
    assert "Możesz proszę powtórzyć" in spoken


def test_misheard_answer_in_text_chat_never_says_it_did_not_hear() -> None:
    call = Call("text")
    call.turn("Ile kosztuje przelew zagraniczny?")
    _, spoken = call.turn("Ponad 200.")
    assert "dosłysz" not in spoken
