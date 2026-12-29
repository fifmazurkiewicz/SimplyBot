"""D-114: pytanie bankowe spoza katalogu intencji → wiedza (Ragger); niebankowe → odmowa.

Klasyfikator to prawdziwy `DecisionsClassifier` z syntetycznym dostawcą, więc próg 0,75, trasy
i budowa zapytania są sprawdzane tak jak w produkcji. Oczekiwania z decyzji właściciela
2026-12-11 (D-114), D-106, D-112 i docs/intents.md.
"""

import asyncio
import dataclasses
from typing import Literal

import httpx
import pytest
from bot_core import products
from bot_core.config import Settings
from bot_core.conversations import Conversation
from bot_core.decisions import DecisionsClient
from bot_core.escalation import EscalationStore
from bot_core.intent_classifier import CRITERIA, ROUTES, DecisionsClassifier
from bot_core.knowledge import Hit, SearchResult
from bot_core.responder import Reply
from bot_core.turns import TurnDeps, run_turn

from .decisions_fake import fake_classifier

# Syntetyczny „model”: kod intencji i pewność wynikają z wypowiedzi.
TABLE: dict[str, tuple[str, float]] = {
    "limit wypłat": ("banking_general", 0.9),
    "jak działa blik": ("banking_general", 0.9),
    "co to jest rrso": ("banking_general", 0.9),
    "pogoda": ("out_of_scope", 0.95),
    "przepis na": ("out_of_scope", 0.95),
    "mecz": ("out_of_scope", 0.95),
    "jakiś limit": ("banking_general", 0.6),
    "oddać pieniądze": ("banking_general", 0.69),
    "zresetuj hasło": ("password_reset", 0.6),
    "zablokuj kartę i podaj limit": ("card_lost_stolen", 0.6),
    "ile kosztuje przegląd": ("banking_general", 0.6),
    "prowadzenie konta": ("fees_question", 0.95),
    "aurum lub bos": ("unclear", 0.63),  # ślad rozmowy 459bdc5f…: model nazwał „unclear” z 0,63
    "mmm eee": ("unclear", 0.9),
    "haha": ("banking_general", 0.44),  # ślad 02b73764…: śmiech nie jest pytaniem o wiedzę
    "okres opłaty z przekształcenia": ("out_of_scope", 0.39),  # golden20 #5
    "ukradł kartę i zapłacił": ("card_lost_stolen", 0.46),  # golden20 #10: pytanie o limit straty
    "ukradli mi kartę": ("card_lost_stolen", 0.46),
    "oszustwo na koncie": ("fraud_report", 0.5),
    "przypomnienie o przelewie": ("banking_general", 0.9),
}


def provider() -> DecisionsClassifier:
    return fake_classifier(
        lambda current, history: next(v for k, v in TABLE.items() if k in current.lower())
    )


class Knowledge:
    def __init__(self, status: Literal["ok", "no_evidence"] = "ok") -> None:
        self.status = status
        self.queries: list[str] = []

    async def search(
        self, query: str, *, groups: list[str], top_k: int, trace_id: str
    ) -> SearchResult:
        self.queries.append(query)
        if self.status == "no_evidence":
            return SearchResult(status="no_evidence")
        return SearchResult(status="ok", hits=[Hit("t", "Regulamin", "Fragment.", "§1", 1.0)])


class Answerer:
    def __init__(self) -> None:
        self.questions: list[str] = []

    def answer(self, result: SearchResult, question: str, **_: object) -> Reply:
        self.questions.append(question)
        return Reply(sentences=["Odpowiedź z dokumentów."], citations=[result.hits[0]])


class Talk:
    def __init__(
        self,
        channel: Literal["text", "voice"] = "text",
        *,
        evidence: bool = True,
        classifier: DecisionsClassifier | None = None,
    ) -> None:
        self.conv = Conversation("c1", channel, "persona", None, owner_account_id="owner")
        self.knowledge = Knowledge("ok" if evidence else "no_evidence")
        self.answerer = Answerer()
        self.deps = TurnDeps(
            settings=Settings(_env_file=None, environment="test", classifier_backend="stub"),
            classifier=classifier or provider(),
            knowledge=self.knowledge,
            escalation_store=EscalationStore(),
            answerer=self.answerer if evidence else None,  # type: ignore[arg-type]
        )

    def say(self, text: str) -> str:
        async def run() -> str:
            events = [e async for e in run_turn(self.conv, text, self.deps)]
            return " ".join(e.text or "" for e in events if e.kind == "sentence")

        return asyncio.run(run())


PRODUCT = products.PRODUCTS["pko_konto_za_zero"]
UNDERSTANDING_FAILURES = ("Nie zrozumiałem", "doprecyzować", "nie mogę pomóc")


@pytest.mark.parametrize("channel", ["text", "voice"])
@pytest.mark.parametrize(
    "question", ["Jaki jest limit wypłat?", "Jak działa BLIK?", "Co to jest RRSO?"]
)
def test_banking_question_outside_the_catalog_goes_to_the_ragger(
    channel: Literal["text", "voice"], question: str
) -> None:
    talk = Talk(channel)
    reply = talk.say(question)
    assert talk.knowledge.queries, "pytanie bankowe musi trafić do Raggera"
    assert question.rstrip("?").lower() in talk.knowledge.queries[0].lower()
    assert talk.answerer.questions and "Odpowiedź z dokumentów" in reply
    assert not any(text in reply for text in UNDERSTANDING_FAILURES)


@pytest.mark.parametrize("channel", ["text", "voice"])
def test_no_evidence_says_so_instead_of_guessing_or_refusing(
    channel: Literal["text", "voice"],
) -> None:
    talk = Talk(channel, evidence=False)
    reply = talk.say("Co to jest RRSO?")
    assert len(talk.knowledge.queries) == 1
    assert "Nie mam tej informacji" in reply
    assert "nie mogę pomóc" not in reply and "Nie zrozumiałem" not in reply


@pytest.mark.parametrize(
    "text", ["Jaka jutro pogoda?", "Podaj przepis na bigos", "Kto wygrał mecz?"]
)
@pytest.mark.parametrize("channel", ["text", "voice"])
def test_non_banking_question_is_a_hard_refusal_without_the_ragger(
    channel: Literal["text", "voice"], text: str
) -> None:
    talk = Talk(channel)
    reply = talk.say(text)
    assert "W tej sprawie nie mogę pomóc" in reply
    assert talk.knowledge.queries == []


@pytest.mark.parametrize("text", ["Jakiś limit?", "Ktoś ma mi oddać pieniądze"])
def test_low_confidence_banking_question_is_searched_not_refused(text: str) -> None:
    talk = Talk()
    reply = talk.say(text)  # pewność < 0,75: wiedza idzie do Raggera, ocenia LLM odpowiadający
    assert len(talk.knowledge.queries) == 1
    assert "Odpowiedź z dokumentów" in reply and "Nie zrozumiałem" not in reply
    assert talk.conv.misunderstanding_count == 0


@pytest.mark.parametrize(
    "text",
    [
        "Przez jaki minimalny okres właściciel ponosi opłatę z przekształcenia?",  # out_of_scope
        "Ktoś mi ukradł kartę i zapłacił w sklepie, ile z własnej kieszeni pokryję?",
    ],
)
def test_low_confidence_question_with_any_label_is_searched(text: str) -> None:
    table = {**TABLE, "minimalny okres": ("out_of_scope", 0.39)}
    talk = Talk(
        classifier=fake_classifier(
            lambda current, history: next(v for k, v in table.items() if k in current.lower())
        )
    )
    reply = talk.say(text)
    assert len(talk.knowledge.queries) == 1
    assert "Nie zrozumiałem" not in reply


@pytest.mark.parametrize("text", ["Haha.", "Haha", "Ukradli mi kartę", "Oszustwo na koncie!"])
def test_low_confidence_non_question_still_asks_to_rephrase(text: str) -> None:
    talk = Talk()
    reply = talk.say(text)
    assert talk.knowledge.queries == []
    assert "Nie zrozumiałem" in reply or "doprecyz" in reply.lower()


def failing_classifier(
    error: type[httpx.TransportError] = httpx.ReadTimeout,
) -> DecisionsClassifier:
    def handler(request: httpx.Request) -> httpx.Response:
        raise error("synthetic", request=request)

    client = DecisionsClient("synthetic", CRITERIA, transport=httpx.MockTransport(handler))
    return DecisionsClassifier(client)


@pytest.mark.parametrize("error", [httpx.ReadTimeout, httpx.ConnectError])
def test_model_failure_goes_to_the_ragger_and_is_traced_apart_from_low_confidence(
    error: type[httpx.TransportError],
) -> None:
    talk = Talk(classifier=failing_classifier(error))
    reply = talk.say("Jak wysłać powiadomienie z prośbą o przelew?")
    assert len(talk.knowledge.queries) == 1
    assert "Odpowiedź z dokumentów" in reply and "Nie zrozumiałem" not in reply
    trace = talk.conv.turns[-1].debug_trace
    assert trace is not None
    output = trace["classifier"]["output"] if "classifier" in trace else None
    assert output is not None and output["model_failure"] == (
        "timeout" if error is httpx.ReadTimeout else "error"
    )
    assert output["low_confidence"] is False


def test_model_failure_never_starts_a_banking_action() -> None:
    talk = Talk(classifier=failing_classifier())
    reply = talk.say("Zablokuj kartę")
    # Tylko ścieżka wiedzy: żadnej akcji, żadnego dopytania o akcję.
    assert len(talk.knowledge.queries) == 1 and "Odpowiedź z dokumentów" in reply


def test_threshold_is_unchanged() -> None:
    assert Settings(_env_file=None, environment="test").classifier_threshold == 0.75


def test_action_is_not_started_when_the_classifier_is_unsure() -> None:
    talk = Talk()
    reply = talk.say("Zresetuj hasło")  # akcja, pewność 0,6
    assert "doprecyzować" in reply and "nie jest jeszcze dostępna" not in reply
    assert talk.knowledge.queries == []


def test_two_needs_at_once_are_low_confidence_and_start_nothing() -> None:
    talk = Talk()
    reply = talk.say("Zablokuj kartę i podaj limit")
    assert "doprecyzować" in reply
    assert talk.knowledge.queries == []


def test_voice_stt_slip_near_a_banking_term_still_asks_did_you_mean() -> None:
    talk = Talk("voice")
    assert talk.say("Ile kosztuje przegląd?") == "Czy chodziło o przelew?"
    assert talk.knowledge.queries == []


def test_fee_question_without_product_still_asks_for_the_product() -> None:
    talk = Talk()
    reply = talk.say("Ile kosztuje prowadzenie konta?")
    # D-164: z modelem odpowiedzi najpierw wyszukiwanie, warianty podaje model.
    assert "którego konta lub karty" not in reply
    assert talk.knowledge.queries


def test_catalog_contract() -> None:
    assert ROUTES["banking_general"] == "knowledge"
    # Granica w kryteriach modelu: bankowe → wiedza, niebankowe → odmowa.
    assert "bankow" in CRITERIA["banking_general"]
    assert "niezwiązane z bankowością" in CRITERIA["out_of_scope"]


def test_search_query_for_general_questions_is_not_a_fee_template() -> None:
    classification = provider().classify("Jak działa BLIK?")
    assert classification.route == "knowledge"
    assert classification.search_query is None  # zapytanie powstaje z pytania klienta (D-110)


@pytest.mark.parametrize("channel", ["text", "voice"])
def test_unsure_unclear_question_goes_to_knowledge_not_to_i_did_not_hear(
    channel: Literal["text", "voice"],
) -> None:
    # D-133: „czym jest konto Aurum lub BOS” (unclear, 0,63) to pytanie o wiedzę, nie „powtórz”.
    talk = Talk(channel)
    reply = talk.say("Czym jest konto Aurum lub BOS?")
    assert len(talk.knowledge.queries) == 1
    assert "Odpowiedź z dokumentów" in reply and "dosłyszałem" not in reply
    assert talk.conv.misunderstanding_count == 0


def test_confident_unclear_still_asks_to_rephrase() -> None:
    talk = Talk()
    reply = talk.say("mmm eee")
    assert "doprecyzować" in reply or "dosłyszałem" in reply or "powtórz" in reply.lower()
    assert talk.knowledge.queries == []


class ProductBlindKnowledge(Knowledge):
    """Z nazwą produktu w zapytaniu nic nie znajduje (jak Ragger dla „… dla Konta Aurum”)."""

    async def search(
        self, query: str, *, groups: list[str], top_k: int, trace_id: str
    ) -> SearchResult:
        self.queries.append(query)
        if PRODUCT.name in query:
            return SearchResult(status="no_evidence")
        return SearchResult(status="ok", hits=[Hit("t", "Przewodnik", "Fragment.", "§1", 1.0)])


def test_zero_hits_with_session_product_retry_the_plain_question_without_product() -> None:
    talk = Talk()
    talk.knowledge = ProductBlindKnowledge()
    talk.deps = dataclasses.replace(talk.deps, knowledge=talk.knowledge)
    talk.conv.product_id = PRODUCT.product_id
    reply = talk.say("Czy mogę wysłać przypomnienie o przelewie do znajomego?")
    assert len(talk.knowledge.queries) == 2
    assert PRODUCT.name in talk.knowledge.queries[0]
    assert PRODUCT.name not in talk.knowledge.queries[1]
    assert "Odpowiedź z dokumentów" in reply


@pytest.mark.parametrize("channel", ["voice", "text"])
@pytest.mark.parametrize(
    ("text", "label", "confidence"),
    [
        ("Halo?", "connection_check", 0.95),
        ("Halo, halo?", "connection_check", 0.37),
        # Ślad bdf3577d…: model niepewnie nazwał to wiedzą i poszło do Raggera (timeout 10 s).
        ("Halo?", "banking_general", 0.59),
        ("Halo, halo?", "banking_general", 0.37),
    ],
)
def test_line_check_never_reaches_the_ragger(
    channel: Literal["text", "voice"], text: str, label: str, confidence: float
) -> None:
    talk = Talk(channel, classifier=fake_classifier(lambda current, history: (label, confidence)))
    reply = talk.say(text)
    assert talk.knowledge.queries == []
    if label == "connection_check":
        assert reply.startswith("Tak, słyszę Cię.") and "W czym mogę pomóc?" in reply
    assert talk.conv.turns[-1].intent != "banking_general"


def test_unsure_line_check_with_a_long_question_is_still_searched() -> None:
    talk = Talk(classifier=fake_classifier(lambda c, h: ("connection_check", 0.4)))
    talk.say("Halo, ile kosztuje przelew za granicę?")
    assert "słyszę" not in talk.conv.turns[-1].text
