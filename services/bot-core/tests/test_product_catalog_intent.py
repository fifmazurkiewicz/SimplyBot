"""D-111: „jakie produkty są dostępne?” → lista z katalogu, bez Raggera i LLM."""

import asyncio
from typing import Literal

import pytest
from bot_core.classifier import Classification
from bot_core.config import Settings
from bot_core.conversations import Conversation
from bot_core.escalation import EscalationStore
from bot_core.knowledge import SearchResult
from bot_core.llm_classifier import ROUTES, Prediction
from bot_core.products import PRODUCTS
from bot_core.turns import TurnDeps, run_turn

CATALOG = Classification(intent="product_catalog", route="meta", intents=("product_catalog",))
FEES = Classification(
    intent="fees_question",
    route="knowledge",
    intents=("fees_question",),
    search_query="Opłata za przelew",
)


class ByText:
    def __init__(self, table: dict[str, Classification]) -> None:
        self.table = table

    def classify(self, text: str) -> Classification:
        return next((c for key, c in self.table.items() if key in text), FEES)


class Knowledge:
    def __init__(self) -> None:
        self.queries: list[str] = []

    async def search(
        self, query: str, *, groups: list[str], top_k: int, trace_id: str
    ) -> SearchResult:
        self.queries.append(query)
        return SearchResult(status="no_evidence")


def talk(conv: Conversation, knowledge: Knowledge, *utterances: str) -> list[str]:
    deps = TurnDeps(
        settings=Settings(_env_file=None, environment="test", classifier_backend="stub"),
        classifier=ByText({"dostępne": CATALOG, "macie": CATALOG, "kart": CATALOG}),
        knowledge=knowledge,
        escalation_store=EscalationStore(),
    )

    async def run() -> list[str]:
        replies = []
        for text in utterances:
            events = [e async for e in run_turn(conv, text, deps)]
            replies.append(" ".join(e.text for e in events if e.text))
        return replies

    return asyncio.run(run())


def conversation(channel: Literal["text", "voice"] = "text") -> Conversation:
    return Conversation("synthetic", channel, "persona", None, owner_account_id="owner")


def test_catalog_intent_is_a_known_meta_route() -> None:
    assert ROUTES["product_catalog"] == "meta"
    assert Prediction.model_validate(
        {"intents": ["product_catalog"], "confidence": 0.9, "slots": {}}
    )


def test_text_lists_all_accounts_and_cards_and_asks_which_product() -> None:
    knowledge = Knowledge()
    (reply,) = talk(conversation(), knowledge, "jakie produkty są dostępne?")
    for name in (
        PRODUCTS["pko_konto_za_zero"].name,
        PRODUCTS["konto_aurum"].name,
        PRODUCTS["karta_kredytowa_visa_infinite"].name,
    ):
        assert name in reply
    assert "Którego produktu dotyczy pytanie?" in reply
    assert "i inne" not in reply
    assert knowledge.queries == []  # bez Raggera
    assert "Nie zrozumiałem" not in reply


def test_voice_lists_few_items_and_i_inne() -> None:
    (reply,) = talk(conversation("voice"), Knowledge(), "jakie produkty są dostępne?")
    assert "i inne" in reply
    assert reply.count("PKO") <= 4
    assert PRODUCTS["konto_inteligo"].name not in reply


def test_category_follows_the_question() -> None:
    (reply,) = talk(conversation(), Knowledge(), "jakie macie karty?")
    assert PRODUCTS["pko_plac_pozniej"].name in reply
    assert PRODUCTS["pko_konto_za_zero"].name not in reply


def test_list_during_fee_clarification_returns_to_original_question() -> None:
    conv, knowledge = conversation(), Knowledge()
    first, listing, chosen = talk(
        conv,
        knowledge,
        "ile kosztuje przelew",
        "a jakie są dostępne?",
        "PKO Konto za Zero",
    )
    assert "którego konta lub karty" in first
    assert PRODUCTS["pko_konto_za_zero"].name in listing
    assert "Którego z nich dotyczy Twoje pytanie?" in listing
    assert conv.pending_clarification is not None or "Nie zrozumiałem" not in chosen
    # wybór produktu wraca do pierwotnego pytania o opłatę za przelew (zapytanie do Raggera)
    assert any("przelew" in q.lower() for q in knowledge.queries)
    assert conv.product_id == "pko_konto_za_zero"


@pytest.mark.parametrize("text", ["jakie produkty są dostępne?", "a jakie są dostępne?"])
def test_list_does_not_assume_client_owns_product(text: str) -> None:
    conv = conversation()
    talk(conv, Knowledge(), text)
    assert conv.product_id is None


UNCLEAR = Classification(intent="unclear", route="meta", intents=("unclear",), confidence=0.3)


@pytest.mark.parametrize(
    "text", ["Jakie są dostępne?", "Jakie są dostępne produkty?", "jakie są dostępne produkty"]
)
def test_voice_catalog_question_gets_short_list_even_when_classifier_says_unclear(
    text: str,
) -> None:
    """Rozmowa głosowa właściciela: zamiast „Nie dosłyszałem” krótka lista + pytanie o produkt."""
    deps = TurnDeps(
        settings=Settings(_env_file=None, environment="test", classifier_backend="stub"),
        classifier=ByText({"dostępne": UNCLEAR}),
        knowledge=Knowledge(),
        escalation_store=EscalationStore(),
    )

    async def run() -> str:
        events = [e async for e in run_turn(conversation("voice"), text, deps)]
        return " ".join(e.text for e in events if e.text)

    reply = asyncio.run(run())
    assert "Nie dosłyszałem" not in reply
    assert "i inne" in reply
    assert "Którego produktu dotyczy pytanie?" in reply


def test_voice_list_after_fee_question_keeps_pending_and_returns_to_it() -> None:
    conv, knowledge = conversation("voice"), Knowledge()
    first, listing, _ = talk(
        conv, knowledge, "ile kosztuje przelew", "jakie macie karty", "PKO Płać Później"
    )
    assert "którego konta lub karty" in first
    assert "i inne" in listing and "Którego z nich dotyczy Twoje pytanie?" in listing
    assert any("przelew" in q.lower() for q in knowledge.queries)
