"""D-166: pytanie-propozycja z końca odpowiedzi i krótka zgoda / odmowa klienta.

Źródło: rozmowa 74ef5ded… (grupa simplybot) — „Tak, mam Konto Bursztyn Plus.” po tabeli opłat
dawało „Nie zrozumiałem”, a „Konto Bursztyn Junior” z tabeli bota stawało się produktem pko_junior.
"""

import asyncio

from bot_core import turns
from bot_core.config import Settings
from bot_core.conversations import Conversation, StoredTurn
from bot_core.escalation import EscalationStore
from bot_core.intent_classifier import DecisionsClassifier
from bot_core.knowledge import Hit, SearchResult
from bot_core.responder import Reply
from bot_core.turns import TurnDeps, run_turn

from .decisions_fake import fake_classifier

TABLE_Q = "Czy chcesz sprawdzić szczegóły dla konkretnego konta?"
NEXT_Q = "Czy chciałby Pan dowiedzieć się o przelewach natychmiastowych?"


def classify(current: str, history: str) -> tuple[str, float]:
    """Model jak w śladzie: krótkie zdanie z nazwą produktu to unclear (0.58)."""
    low = current.strip(" .!?").lower()
    if low == "nie, dziękuję":
        return "goodbye", 0.9
    if low.startswith("tak"):
        return "unclear", 0.58
    return "banking_general", 0.9


class Answerer:
    def __init__(self) -> None:
        self.questions: list[str] = []

    def answer(self, result: SearchResult, question: str, **_: object) -> Reply:
        self.questions.append(question)
        replies = [
            ["SEPA i SWIFT: Konto Bursztyn, Konto Bursztyn Plus i Konto Bursztyn Junior.", TABLE_Q],
            ["SEPA 0 zł, SWIFT 20 zł.", NEXT_Q],
            ["Krajowe: internet 0 zł, oddział 4 zł.", NEXT_Q],
            ["Trzy darmowe, kolejne 2,99 zł.", "Czy mogę jeszcze w czymś pomóc?"],
            ["2 × 2,99 zł = 5,98 zł."],
        ]
        return Reply(
            sentences=replies[min(len(self.questions) - 1, 4)],
            citations=[result.hits[0]],
            knowledge_answer={"offer": ""},
        )


class Knowledge:
    def __init__(self) -> None:
        self.queries: list[str] = []

    async def search(self, query: str, **_: object) -> SearchResult:
        self.queries.append(query)
        return SearchResult(status="ok", hits=[Hit("t", "Taryfa", "Opłaty…", "s", 1)])


class Talk:
    def __init__(
        self, classifier: DecisionsClassifier | None = None, channel: str = "chat"
    ) -> None:
        self.conv = Conversation("c1", channel, "persona", "simplybot", owner_account_id="o")  # type: ignore[arg-type]
        self.answerer = Answerer()
        self.knowledge = Knowledge()
        self.deps = TurnDeps(
            settings=Settings(_env_file=None, environment="test", classifier_backend="stub"),
            classifier=classifier or fake_classifier(classify),
            knowledge=self.knowledge,
            escalation_store=EscalationStore(),
            answerer=self.answerer,  # type: ignore[arg-type]
        )

    def say(self, text: str) -> str:
        async def go() -> list[turns.TurnEvent]:
            return [e async for e in run_turn(self.conv, text, self.deps)]

        events = asyncio.run(go())
        return " ".join(e.text or "" for e in events if e.kind == "sentence")


def test_full_sequence_keeps_offer_and_client_product() -> None:
    talk = Talk()
    talk.say("Ile kosztuje przelew zagraniczny?")
    assert talk.conv.pending_offer == TABLE_Q  # model zostawił offer pusty

    reply = talk.say("Tak, mam Konto Bursztyn Plus.")
    assert "Nie zrozumiałem" not in reply and "SEPA 0 zł" in reply
    assert "Konto Bursztyn Plus" in talk.answerer.questions[-1]
    assert talk.conv.pending_offer == NEXT_Q

    talk.say("A takie przelewy między polskim a polskim kontem?")
    assert talk.conv.pending_offer == NEXT_Q

    reply = talk.say("Tak.")
    assert "2,99" in reply
    assert "Konto Bursztyn Plus" in talk.answerer.questions[-1]  # produkt klienta zachowany
    assert talk.conv.pending_offer is not None

    reply = talk.say("Nie. jeżeli zrobiłem takich przelewów pięć, to ile zapłacę?")
    assert "5,98" in reply
    question = talk.answerer.questions[-1]
    assert "pięć" in question and "Nie." not in question and "Bursztyn Plus" in question

    reply = talk.say("Nie, dziękuję.")
    assert "Do widzenia" in reply and talk.conv.ended


def test_client_named_account_is_not_replaced_by_catalog_product() -> None:
    talk = Talk()
    talk.say("Ile kosztuje przelew zagraniczny?")
    talk.say("Tak, mam Konto Bursztyn Plus.")
    assert talk.conv.product_id is None  # „Junior” z tabeli bota to nie pko_junior


def test_partial_name_in_bot_table_does_not_select_catalog_product() -> None:
    talk = Talk()
    talk.say("Ile kosztuje przelew zagraniczny?")  # bot wymienia „Konto Bursztyn Junior”
    assert turns._confirmed_bot_product(talk.conv, "Tak, mam to konto") is None
    assert talk.conv.product_id is None


def test_full_catalog_name_still_confirmed() -> None:
    talk = Talk()
    talk.conv.turns.append(
        StoredTurn(role="bot", text="Dla PKO Junior opłata wynosi 0 zł.", intent="x")
    )
    named = turns._confirmed_bot_product(talk.conv, "Tak, taką mam")
    assert named is not None and named.product_id == "pko_junior"


def test_voice_accepts_yes_with_product_before_classifier() -> None:
    talk = Talk(channel="voice")
    talk.say("Ile kosztuje przelew zagraniczny?")
    reply = talk.say("Tak, mam Konto Bursztyn Plus.")
    assert "Nie zrozumiałem" not in reply and "SEPA" in reply
