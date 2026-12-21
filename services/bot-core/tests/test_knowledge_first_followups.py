"""D-115: poprawki po rozmowie właściciela (2026-12-11): pożyczki, cytat, dopytanie z kontekstem.

Klasyfikator i odpowiadacz to prawdziwe klienty z syntetycznym dostawcą, więc trasy, historia
i budowa promptu są sprawdzane tak jak w produkcji. Oczekiwania z rozmowy właściciela, D-106,
D-111 i D-112.
"""

import asyncio
import json
from typing import Literal

import httpx
import pytest
from bot_core import products
from bot_core.answer import KnowledgeAnswerer, citation_line
from bot_core.config import Settings
from bot_core.conversations import Conversation
from bot_core.escalation import EscalationStore
from bot_core.knowledge import Hit, SearchResult
from bot_core.llm_classifier import LLMClassifier
from bot_core.openrouter import OpenRouterClient
from bot_core.turns import TurnDeps, run_turn

from .test_bot_core_classifier import arguments, tool_response

# Syntetyczny „model” klasyfikatora; „wiesz coś o pożyczkach” celowo daje product_catalog
# (błąd z rozmowy właściciela) — kod ma to naprawić niezależnie od modelu.
TABLE: dict[str, tuple[list[str], dict[str, str]]] = {
    "wiesz coś o pożyczkach": (["product_catalog"], {}),
    "opowiedz o kredycie": (["product_catalog"], {}),
    "jakie macie pożyczki": (["product_catalog"], {}),
    "jakie produkty są dostępne": (["product_catalog"], {}),
    "jakie macie konta": (["product_catalog"], {}),
    "czym jest konto aurum": (["banking_general"], {}),
    "wypłat": (["fees_question"], {"fee_topic": "atm"}),
}


def classifier() -> LLMClassifier:
    def handle(request: httpx.Request) -> httpx.Response:
        text = json.loads(request.content)["messages"][-1]["content"].lower()
        intents, slots = next(v for k, v in TABLE.items() if k in text)
        args = arguments(intents=intents, slots=slots, confidence=0.95)
        return httpx.Response(200, json=tool_response(args))

    return LLMClassifier(OpenRouterClient("synthetic", transport=httpx.MockTransport(handle)))


class Knowledge:
    def __init__(self) -> None:
        self.queries: list[str] = []

    async def search(
        self, query: str, *, groups: list[str], top_k: int, trace_id: str
    ) -> SearchResult:
        self.queries.append(query)
        return SearchResult(
            status="ok",
            hits=[Hit("02aaaaaa", "02-dzial-i-pko-konto-za-zero", "Wypłaty bezpłatne.", "s. 4", 1)],
        )


def answerer(seen: list[dict[str, object]]) -> KnowledgeAnswerer:
    """Model pyta o produkt tylko wtedy, gdy nie ma go ani w pytaniu, ani w rozmowie."""

    def handle(request: httpx.Request) -> httpx.Response:
        payload = json.loads(json.loads(request.content)["messages"][-1]["content"])
        seen.append(payload)
        known = "Konto za Zero" in f"{payload['question']} {payload['conversation']}"
        args = {
            "sentences": (
                ["Wypłaty są bezpłatne."] if known else ["O jaki rodzaj bankomatu chodzi?"]
            ),
            "sources": [0],
            "needs_clarification": not known,
        }
        body = tool_response(args, usage={"cost": 0.001})
        body["choices"][0]["message"]["tool_calls"][0]["function"]["name"] = "answer_knowledge"
        body["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"] = json.dumps(args)
        return httpx.Response(200, json=body)

    return KnowledgeAnswerer(OpenRouterClient("synthetic", transport=httpx.MockTransport(handle)))


class Talk:
    def __init__(self, channel: Literal["text", "voice"] = "text") -> None:
        self.conv = Conversation("c1", channel, "persona", None, owner_account_id="owner")
        self.knowledge = Knowledge()
        self.seen: list[dict[str, object]] = []
        self.deps = TurnDeps(
            settings=Settings(_env_file=None, environment="test", classifier_backend="stub"),
            classifier=classifier(),
            knowledge=self.knowledge,
            escalation_store=EscalationStore(),
            answerer=answerer(self.seen),
        )

    def say(self, text: str) -> str:
        async def run() -> str:
            events = [e async for e in run_turn(self.conv, text, self.deps)]
            return " ".join(e.text or "" for e in events if e.kind == "sentence")

        return asyncio.run(run())


@pytest.mark.parametrize(
    "question",
    ["A wiesz coś o pożyczkach?", "Opowiedz o kredycie hipotecznym", "Jakie macie pożyczki?"],
)
def test_asking_what_the_bank_knows_about_loans_goes_to_the_ragger_not_the_product_list(
    question: str,
) -> None:
    talk = Talk()
    talk.say("Czym jest konto Aurum?")
    reply = talk.say(question)
    assert len(talk.knowledge.queries) == 2, "pytanie o pożyczki musi trafić do Raggera"
    assert "W ofercie są" not in reply


def test_product_list_is_grouped_and_includes_loans() -> None:
    reply = Talk().say("Jakie produkty są dostępne?")
    assert "konta: " in reply and "karty: " in reply and "kredyty i pożyczki: " in reply
    assert "Kredyt konsolidacyjny" in reply and "Pożyczka hipoteczna" in reply
    assert "Kredyty konsumpcyjne" in reply and "Kredyt hipoteczny" in reply


def test_account_list_request_stays_a_list_of_accounts_only() -> None:
    talk = Talk()
    reply = talk.say("Jakie macie konta?")
    assert "konta: " in reply and "kredyt" not in reply.lower()
    assert talk.knowledge.queries == []


def test_voice_list_stays_short_but_mentions_a_loan() -> None:
    reply = Talk("voice").say("Jakie produkty są dostępne?")
    first = reply.split(".")[0]
    assert first.count(",") <= 3 and "i inne" in first
    assert "Kredyt" in first or "Pożyczka" in first


@pytest.mark.parametrize(
    ("title", "locator", "with_locator", "expected"),
    [
        (
            "02-dzial-i-pko-konto-za-zero",
            "02-dzial-i-pko-konto-za-zero, s.",
            True,
            "Źródło: 02-dzial-i-pko-konto-za-zero",
        ),
        (
            "02-dzial-i-pko-konto-za-zero",
            "02-dzial-i-pko-konto-za-zero, s. 4",
            True,
            "Źródło: 02-dzial-i-pko-konto-za-zero, s. 4",
        ),
        ("Regulamin", "s. 7", True, "Źródło: Regulamin, s. 7"),
        ("Regulamin", "s.", True, "Źródło: Regulamin"),
        ("Regulamin", "", True, "Źródło: Regulamin"),
        ("Regulamin", "s. 7", False, "Źródło: Regulamin"),
    ],
)
def test_citation_has_no_duplicate_source_and_no_empty_page_marker(
    title: str, locator: str, with_locator: bool, expected: str
) -> None:
    assert citation_line(title, locator, with_locator=with_locator) == expected


def test_answer_cites_each_source_once_with_the_page_number() -> None:
    talk = Talk()
    reply = talk.say("Ile wynosi wypłata w Konto za Zero?")
    assert "Źródło:" not in reply  # lokalizacja (s. 4) jest w panelu „Źródła”
    assert reply.count("dokument") >= 1


def test_follow_up_about_two_withdrawals_keeps_the_product_and_does_not_ask_what_is_known() -> None:
    talk = Talk()
    first = talk.say("Ile kosztuje wypłata z bankomatu w Konto za Zero?")
    assert "bezpłatne" in first
    second = talk.say("A jak zrobię dwa takie wypłaty?")
    assert "rodzaj bankomatu" not in second and "bezpłatne" in second
    assert talk.conv.product_id == "pko_konto_za_zero"
    # Odpowiadacz dostał poprzednią wymianę, więc nie musiał dopytywać o to, co już padło.
    assert "Konto za Zero" in str(talk.seen[-1]["conversation"])


def test_follow_up_still_asks_when_the_product_is_really_unknown() -> None:
    talk = Talk()
    reply = talk.say("A jak zrobię dwa takie wypłaty?")
    assert "którego konta lub karty" in reply  # D-106: bez produktu nie zgadujemy taryfy
    assert products.PRODUCTS["pko_konto_za_zero"].name not in reply
