"""D-147: akceptacja propozycji bota, niepewność akcja/wiedza i komunikat dopytania.

Scenariusz źródłowy: rozmowa eed743c1 (głos) — bot proponuje „Czy chcesz dowiedzieć się więcej
o zmianie hasła…?”, klient mówi „Tak.”, a bot odpowiada „Nie dosłyszałem dokładnie”.
"""

import asyncio
from typing import Any

from bot_core.answer import Answer
from bot_core.bank_client import FakeBankClient
from bot_core.config import Settings
from bot_core.conversations import Conversation, ConversationStore
from bot_core.escalation import EscalationStore
from bot_core.flows import FlowEngine, FlowStateStore
from bot_core.intent_classifier import DecisionsClassifier
from bot_core.knowledge import Hit, SearchResult
from bot_core.responder import Reply, clarify_unclear
from bot_core.turns import TurnDeps, TurnEvent, run_turn

from .decisions_fake import classified, fake_classifier

OFFER = "Jak zmienić hasło do serwisu internetowego?"
PROPOSAL = "Czy chcesz dowiedzieć się więcej o zmianie hasła do serwisu internetowego?"


class Knowledge:
    def __init__(self) -> None:
        self.queries: list[str] = []

    async def search(
        self, query: str, *, groups: list[str], top_k: int, trace_id: str
    ) -> SearchResult:
        self.queries.append(query)
        return SearchResult(status="ok", hits=[Hit("t", "Instrukcja", "Hasło zmienisz…", "s", 1)])


class Answerer:
    """Pierwsza odpowiedź niesie propozycję; kolejne to zwykłe odpowiedzi z dokumentów."""

    def __init__(self, offer: str = OFFER) -> None:
        self.offer = offer
        self.questions: list[str] = []

    def answer(self, result: SearchResult, question: str, **_: object) -> Reply:
        self.questions.append(question)
        if len(self.questions) == 1:
            return Reply(
                sentences=["Hasło zmienisz w serwisie.", PROPOSAL],
                citations=[result.hits[0]],
                knowledge_answer={"offer": self.offer},
            )
        return Reply(sentences=["Wejdź w Ustawienia i wybierz Zmień hasło."])


def accepting(current: str, history: str) -> tuple[str, float]:
    """Model: z propozycją w historii „tak” to zgoda, „nie” to pożegnanie, reszta to wiedza."""
    if current.strip(" .!?").lower() in {"tak", "poproszę", "chętnie", "dawaj"}:
        return "accept_offer", 0.57  # pewność jak w śladzie: nie może blokować zgody
    if current.strip(" .!?").lower() == "nie, dziękuję":
        return "goodbye", 0.9
    return "banking_general", 0.9


class Talk:
    def __init__(
        self, classifier: DecisionsClassifier, *, channel: str = "voice", offer: str = OFFER
    ) -> None:
        self.conv = Conversation("c1", channel, "persona", None, owner_account_id="owner")  # type: ignore[arg-type]
        self.knowledge = Knowledge()
        self.answerer = Answerer(offer)
        self.deps = TurnDeps(
            settings=Settings(_env_file=None, environment="test", classifier_backend="stub"),
            classifier=classifier,
            knowledge=self.knowledge,
            escalation_store=EscalationStore(),
            answerer=self.answerer,  # type: ignore[arg-type]
        )

    def say(self, text: str) -> tuple[str, TurnEvent]:
        async def run() -> list[TurnEvent]:
            return [e async for e in run_turn(self.conv, text, self.deps)]

        events = asyncio.run(run())
        return " ".join(e.text or "" for e in events if e.kind == "sentence"), events[-1]


def talk_with_offer(**kwargs: Any) -> Talk:
    talk = Talk(fake_classifier(accepting), **kwargs)
    talk.say("Jak mogę się dostać do swojego konta?")
    return talk


def test_yes_after_offer_answers_the_offered_question() -> None:
    talk = talk_with_offer()
    assert talk.conv.pending_offer == OFFER

    reply, final = talk.say("Tak.")

    assert "Zmień hasło" in reply and "Nie dosłyszałem" not in reply
    assert talk.answerer.questions[-1] == OFFER
    assert OFFER in talk.knowledge.queries[-1] or "hasł" in talk.knowledge.queries[-1]
    assert final.classification is not None and final.classification.route == "knowledge"


def test_offer_is_valid_for_one_turn_only() -> None:
    talk = talk_with_offer()
    talk.say("Jak zmienić PIN?")  # inna wypowiedź zużywa propozycję
    assert talk.conv.pending_offer is None

    reply, _ = talk.say("Tak.")

    assert len(talk.answerer.questions) == 2  # „Tak.” nie zadało propozycji ponownie
    assert "Zmień hasło" not in reply


def test_no_after_offer_declines_without_ending_the_call() -> None:
    talk = talk_with_offer()

    reply, final = talk.say("Nie.")

    assert reply == "Dobrze. W czym jeszcze mogę pomóc?"
    assert not final.end_conversation and not talk.conv.ended
    assert talk.conv.pending_offer is None and len(talk.answerer.questions) == 1


def test_polite_refusal_after_offer_declines_it() -> None:
    talk = talk_with_offer()
    reply, _ = talk.say("Nie trzeba.")
    assert reply == "Dobrze. W czym jeszcze mogę pomóc?"


def test_goodbye_after_the_decline_still_hangs_up() -> None:
    talk = talk_with_offer()
    talk.say("Nie.")

    reply, final = talk.say("Nie, dziękuję.")

    assert "Do widzenia" in reply and final.end_conversation  # D-141 bez zmian


def test_yes_without_offer_asks_again_like_before() -> None:
    talk = Talk(fake_classifier(accepting))

    reply, final = talk.say("Tak.")

    assert talk.knowledge.queries == []
    assert final.classification is not None and final.classification.intent == "unclear"
    assert "Nie dosłyszałem dokładnie" in reply  # transkrypcja „Tak.” jest bardzo krótka


def test_empty_offer_falls_back_to_closing_question() -> None:
    """D-166: model nie wypełnił `offer`, ale odpowiedź kończy się pytaniem-propozycją."""
    talk = Talk(fake_classifier(accepting), offer="")
    talk.say("Jak mogę się dostać do swojego konta?")
    assert talk.conv.pending_offer == PROPOSAL


def test_offer_survives_persistence_roundtrip_state() -> None:
    from bot_core.conversations import _conversation_state

    talk = talk_with_offer()
    assert _conversation_state(talk.conv)["pending_offer"] == OFFER


def test_bank_action_confirmation_wins_over_the_offer() -> None:
    """Aktywny flow (potwierdzenie zastrzeżenia karty) przejmuje „tak”, propozycja przepada."""
    engine = FlowEngine(FakeBankClient(), FlowStateStore(), tool_timeout_s=2.0)
    knowledge = Knowledge()
    answerer = Answerer()
    deps = TurnDeps(
        settings=Settings(_env_file=None, environment="test", classifier_backend="stub"),
        classifier=fake_classifier(accepting),
        knowledge=knowledge,
        escalation_store=EscalationStore(),
        answerer=answerer,  # type: ignore[arg-type]
        flow_engine=engine,
    )
    conversation = ConversationStore().create("text", "pers_marek", None, owner_account_id="test")
    conversation.pending_offer = OFFER

    async def run() -> str:
        await engine.start_flow("card_lost_stolen", conversation)
        events = [e async for e in run_turn(conversation, "tak", deps)]
        assert events[-1].classification is not None
        assert events[-1].classification.intent == "card_lost_stolen"
        return " ".join(e.text or "" for e in events if e.kind == "sentence")

    assert "0012" in asyncio.run(run())
    assert knowledge.queries == [] and conversation.pending_offer is None


def test_information_request_with_low_action_confidence_goes_to_knowledge() -> None:
    """„Chcę się dowiedzieć o zmianie hasła…” (password_reset 0,64) to wiedza, nie unclear."""
    text = "Chcę się dowiedzieć o zmianie hasła do serwisu internetowego."

    result = classified(text, "password_reset", 0.64)

    assert result.route == "knowledge" and result.intent == "banking_general"
    assert not result.clarification_needed


def test_command_with_low_action_confidence_still_asks() -> None:
    result = classified("Zmień mi hasło", "password_reset", 0.64)
    assert result.intent == "unclear" and result.route == "meta"


def test_confident_password_reset_stays_an_action() -> None:
    result = classified("Zapomniałem hasła", "password_reset", 0.95)
    assert result.intent == "password_reset" and result.route == "action"


def test_clear_voice_transcript_is_not_reported_as_misheard() -> None:
    said = " ".join(
        clarify_unclear(channel="voice", transcript="Kupiłem wczoraj zielony rower").sentences
    )
    assert "Nie jestem pewien, o co chodzi" in said and "dosłysz" not in said


def test_garbled_voice_transcript_is_reported_as_misheard() -> None:
    for transcript in ("", "  ", "mm", "ąę ##@ ęę"):
        said = " ".join(clarify_unclear(channel="voice", transcript=transcript).sentences)
        assert "Nie dosłyszałem dokładnie" in said, transcript


def test_text_channel_never_says_misheard() -> None:
    for transcript in (None, "", "mm", "Kupiłem wczoraj zielony rower"):
        said = " ".join(clarify_unclear(channel="text", transcript=transcript).sentences)
        assert "dosłysz" not in said


def test_answer_schema_puts_offer_after_sentences_and_defaults_empty() -> None:
    assert list(Answer.model_json_schema()["properties"]).index("offer") > 0
    assert Answer(sentences=["a"], sources=[]).offer == ""
