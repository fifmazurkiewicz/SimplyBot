"""D-114: pytanie bankowe spoza katalogu intencji → wiedza (Ragger); niebankowe → odmowa.

Klasyfikator to prawdziwy `LLMClassifier` z syntetycznym dostawcą, więc próg 0,75, trasy
i budowa zapytania są sprawdzane tak jak w produkcji. Oczekiwania z decyzji właściciela
2026-12-11 (D-114), D-106, D-112 i docs/intents.md.
"""

import asyncio
import json
from typing import Literal

import httpx
import pytest
from bot_core.config import Settings
from bot_core.conversations import Conversation
from bot_core.escalation import EscalationStore
from bot_core.knowledge import Hit, SearchResult
from bot_core.llm_classifier import PROMPT, ROUTES, LLMClassifier, Prediction
from bot_core.openrouter import OpenRouterClient
from bot_core.responder import Reply
from bot_core.turns import TurnDeps, run_turn

from .test_bot_core_classifier import arguments, tool_response

# Syntetyczny „model”: kod intencji i pewność wynikają z wypowiedzi.
TABLE: dict[str, tuple[list[str], float]] = {
    "limit wypłat": (["banking_general"], 0.9),
    "jak działa blik": (["banking_general"], 0.9),
    "co to jest rrso": (["banking_general"], 0.9),
    "pogoda": (["out_of_scope"], 0.95),
    "przepis na": (["out_of_scope"], 0.95),
    "mecz": (["out_of_scope"], 0.95),
    "jakiś limit": (["banking_general"], 0.6),
    "zresetuj hasło": (["password_reset"], 0.6),
    "zablokuj kartę i podaj limit": (["card_lost_stolen", "banking_general"], 0.9),
    "ile kosztuje przegląd": (["banking_general"], 0.6),
    "prowadzenie konta": (["fees_question"], 0.95),
}


def provider() -> LLMClassifier:
    def handle(request: httpx.Request) -> httpx.Response:
        text = json.loads(request.content)["messages"][-1]["content"].lower()
        intents, confidence = next(v for k, v in TABLE.items() if k in text)
        slots = {"fee_topic": "account"} if intents == ["fees_question"] else {}
        args = arguments(intents=intents, slots=slots, confidence=confidence)
        return httpx.Response(200, json=tool_response(args))

    return LLMClassifier(OpenRouterClient("synthetic", transport=httpx.MockTransport(handle)))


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
        self, channel: Literal["text", "voice"] = "text", *, evidence: bool = True
    ) -> None:
        self.conv = Conversation("c1", channel, "persona", None, owner_account_id="owner")
        self.knowledge = Knowledge("ok" if evidence else "no_evidence")
        self.answerer = Answerer()
        self.deps = TurnDeps(
            settings=Settings(_env_file=None, environment="test", classifier_backend="stub"),
            classifier=provider(),
            knowledge=self.knowledge,
            escalation_store=EscalationStore(),
            answerer=self.answerer if evidence else None,  # type: ignore[arg-type]
        )

    def say(self, text: str) -> str:
        async def run() -> str:
            events = [e async for e in run_turn(self.conv, text, self.deps)]
            return " ".join(e.text or "" for e in events if e.kind == "sentence")

        return asyncio.run(run())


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


def test_low_confidence_banking_question_still_asks_before_searching() -> None:
    talk = Talk()
    reply = talk.say("Jakiś limit?")  # pewność 0,6 < 0,75; próg bez zmian
    assert "doprecyzować" in reply and talk.conv.misunderstanding_count == 1
    assert talk.knowledge.queries == []


def test_threshold_is_unchanged() -> None:
    assert Settings(_env_file=None, environment="test").classifier_threshold == 0.75


def test_action_is_not_started_when_the_classifier_is_unsure() -> None:
    talk = Talk()
    reply = talk.say("Zresetuj hasło")  # akcja, pewność 0,6
    assert "doprecyzować" in reply and "nie jest jeszcze dostępna" not in reply
    assert talk.knowledge.queries == []


def test_action_mixed_with_a_general_question_asks_what_to_start_with() -> None:
    talk = Talk()
    reply = talk.say("Zablokuj kartę i podaj limit")
    assert "Od czego chcesz zacząć?" in reply
    assert talk.knowledge.queries == []


def test_voice_stt_slip_near_a_banking_term_still_asks_did_you_mean() -> None:
    talk = Talk("voice")
    assert talk.say("Ile kosztuje przegląd?") == "Czy chodziło o przelew?"
    assert talk.knowledge.queries == []


def test_fee_question_without_product_still_asks_for_the_product() -> None:
    talk = Talk()
    reply = talk.say("Ile kosztuje prowadzenie konta?")
    assert "którego konta lub karty" in reply
    assert talk.knowledge.queries == []


def test_catalog_contract() -> None:
    assert ROUTES["banking_general"] == "knowledge"
    assert Prediction.model_validate(
        {"intents": ["banking_general"], "confidence": 0.9, "slots": {}}
    )
    # Granica w prompcie: bankowe → wiedza, niebankowe → odmowa; próg w kodzie, nie w prompcie.
    assert "banking_general" in PROMPT and "niebankowe → out_of_scope" in PROMPT
    assert "nie unclear ani\nout_of_scope" in PROMPT


def test_search_query_for_general_questions_is_not_a_fee_template() -> None:
    classification = provider().classify("Jak działa BLIK?")
    assert classification.route == "knowledge"
    assert classification.search_query is None  # zapytanie powstaje z pytania klienta (D-110)
