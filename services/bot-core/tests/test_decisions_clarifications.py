"""D-132: dopytania działają na samym modelu decyzyjnym i lokalnych sygnałach (całe tury)."""

import asyncio
import dataclasses

import httpx
from bot_core.config import Settings
from bot_core.conversations import Conversation
from bot_core.decisions import DecisionsClient
from bot_core.escalation import EscalationStore
from bot_core.intent_classifier import CRITERIA, DecisionsClassifier
from bot_core.knowledge import Hit, SearchResult
from bot_core.responder import Reply
from bot_core.turns import TurnDeps, TurnEvent, run_turn

from .decisions_fake import fake_classifier


class Knowledge:
    def __init__(self) -> None:
        self.queries: list[str] = []

    async def search(
        self, query: str, *, groups: list[str], top_k: int, trace_id: str
    ) -> SearchResult:
        self.queries.append(query)
        hit = Hit("t", "Taryfa", "Wypłata z bankomatu za granicą 3%.", "s. 1", 1.0)
        return SearchResult(status="ok", hits=[hit])


class Answerer:
    def __init__(self, *, ask_channel: bool = False) -> None:
        self.ask_channel = ask_channel

    def answer(self, result: SearchResult, question: str, **_: object) -> Reply:
        if self.ask_channel and "aplikacji" not in question:
            return Reply(
                sentences=["W aplikacji czy w przeglądarce?"],
                knowledge_answer={"needs_clarification": True},
            )
        return Reply(sentences=["Odpowiedź z dokumentów."], citations=[result.hits[0]])


class Talk:
    def __init__(self, classifier: DecisionsClassifier, answerer: Answerer | None = None) -> None:
        self.conv = Conversation("c1", "text", "persona", None, owner_account_id="owner")
        self.knowledge = Knowledge()
        self.deps = TurnDeps(
            settings=Settings(_env_file=None, environment="test", classifier_backend="stub"),
            classifier=classifier,
            knowledge=self.knowledge,
            escalation_store=EscalationStore(),
            answerer=answerer or Answerer(),  # type: ignore[arg-type]
        )

    def say(self, text: str) -> tuple[str, TurnEvent]:
        async def run() -> list[TurnEvent]:
            return [e async for e in run_turn(self.conv, text, self.deps)]

        events = asyncio.run(run())
        return " ".join(e.text or "" for e in events if e.kind == "sentence"), events[-1]


def fees_then_unsure() -> DecisionsClassifier:
    """Pełne pytania to opłaty; krótkie odpowiedzi model ocenia niepewnie."""
    return fake_classifier(
        lambda current, history: ("fees_question", 0.95 if "?" in current else 0.4)
    )


def test_fee_without_product_asks_then_keeps_the_original_activity() -> None:
    talk = Talk(fees_then_unsure())
    reply, _ = talk.say("Ile kosztuje wypłata z bankomatu poza EOG?")
    assert "którego konta lub karty" in reply and talk.knowledge.queries == []

    reply, final = talk.say("Konto za Zero")

    assert "Odpowiedź z dokumentów" in reply
    assert final.classification is not None and final.classification.intent == "fees_question"
    assert final.classification.slots["fee_topic"] == "atm"
    assert "bankomatu" in talk.knowledge.queries[0]


def test_fee_without_activity_asks_for_it_then_for_the_product() -> None:
    talk = Talk(fake_classifier(lambda current, history: ("fees_question", 0.95)))
    reply, _ = talk.say("Ile to kosztuje?")
    assert "jakiej opłaty dotyczy" in reply

    reply, _ = talk.say("za prowadzenie konta")

    assert "którego konta lub karty" in reply and talk.knowledge.queries == []


def test_generic_card_asks_which_card() -> None:
    talk = Talk(fake_classifier(lambda current, history: ("fees_question", 0.95)))
    reply, final = talk.say("Ile kosztuje karta debetowa?")
    assert "o którą kartę" in reply and talk.knowledge.queries == []
    assert final.classification is not None and final.classification.clarification_needed


def test_login_clarification_from_documents_is_completed_by_a_short_answer() -> None:
    classifier = fake_classifier(
        lambda current, history: (
            ("unclear", 0.9) if current == "w aplikacji" else ("login_problem", 0.95)
        )
    )
    talk = Talk(classifier, Answerer(ask_channel=True))
    reply, _ = talk.say("Nie mogę się zalogować")
    assert "W aplikacji czy w przeglądarce?" in reply

    reply, final = talk.say("w aplikacji")

    assert "Odpowiedź z dokumentów" in reply
    assert final.classification is not None and final.classification.intent == "login_problem"
    assert talk.knowledge.queries[-1] == "Nie mogę się zalogować w aplikacji"


def test_low_confidence_asks_to_rephrase_and_starts_nothing() -> None:
    talk = Talk(fake_classifier(lambda current, history: ("card_lost_stolen", 0.5)))
    reply, final = talk.say("coś z tą kartą")
    assert "doprecyzować" in reply and talk.knowledge.queries == []
    assert final.classification is not None and final.classification.route == "meta"


def test_product_answer_still_resolves_when_the_model_fails() -> None:
    talk = Talk(fees_then_unsure())
    talk.say("Ile kosztuje wypłata z bankomatu poza EOG?")
    broken = DecisionsClassifier(
        DecisionsClient(
            "synthetic", CRITERIA, transport=httpx.MockTransport(lambda r: httpx.Response(500))
        )
    )
    talk.deps = dataclasses.replace(talk.deps, classifier=broken)

    reply, _ = talk.say("Konto za Zero")

    assert "Odpowiedź z dokumentów" in reply


def test_repeated_model_outage_hands_over_to_a_consultant() -> None:
    def outage(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500)

    talk = Talk(
        DecisionsClassifier(
            DecisionsClient("synthetic", CRITERIA, transport=httpx.MockTransport(outage))
        )
    )
    for _ in range(2):
        reply, final = talk.say("Pomóżcie mi z kontem")
        assert "doprecyzować" in reply and not final.end_conversation

    _, final = talk.say("Pomóżcie mi z kontem")

    assert final.escalation_reason == "misunderstanding"


def test_new_activity_in_the_answer_beats_the_original_question() -> None:
    talk = Talk(fake_classifier(lambda current, history: ("fees_question", 0.95)))
    talk.say("Ile kosztuje wypłata z bankomatu poza EOG?")

    _, final = talk.say("jednak przelew w Koncie za Zero")

    assert final.classification is not None
    assert final.classification.slots["fee_topic"] == "transfer"


def test_unsure_short_login_answer_is_still_merged_with_the_question() -> None:
    classifier = fake_classifier(
        lambda current, history: (
            ("login_problem", 0.95) if current.startswith("Nie mogę") else ("login_problem", 0.4)
        )
    )
    talk = Talk(classifier, Answerer(ask_channel=True))
    talk.say("Nie mogę się zalogować")

    talk.say("z komputera")

    assert talk.knowledge.queries[-1] == "Nie mogę się zalogować z komputera"
