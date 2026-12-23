"""Kontekst produktu (docs/products-catalog.md): deklaracja → product_id → zapytanie do Raggera."""

import asyncio
from pathlib import Path

from bot_core import products
from bot_core.classifier import Classification
from bot_core.config import Settings
from bot_core.conversations import Conversation
from bot_core.escalation import EscalationStore
from bot_core.knowledge import Hit, SearchResult
from bot_core.turns import TurnDeps, TurnEvent, run_turn

MLODZI = "pko_konto_dla_mlodych"


class FeesClassifier:
    """„Nie rozumiem” dla deklaracji (jak realny LLM); opłaty dla pytań o koszt."""

    def classify(self, text: str) -> Classification:
        if "kosztuje" in text:
            return Classification(
                intent="fees_question", route="knowledge", search_query="Opłata za przelew"
            )
        return Classification(intent="unclear", route="meta", confidence=0.3)


class Knowledge:
    def __init__(self, hits: list[Hit] | None = None) -> None:
        self.queries: list[str] = []
        self.hits = hits or []

    async def search(
        self, query: str, *, groups: list[str], top_k: int, trace_id: str
    ) -> SearchResult:
        self.queries.append(query)
        return SearchResult(status="ok" if self.hits else "no_evidence", hits=self.hits)


def conversation() -> Conversation:
    return Conversation("c1", "text", "p1", None, owner_account_id="a1")


def say(conv: Conversation, knowledge: Knowledge, text: str) -> list[TurnEvent]:
    deps = TurnDeps(
        settings=Settings(_env_file=None, environment="test", classifier_backend="stub"),
        classifier=FeesClassifier(),
        knowledge=knowledge,
        escalation_store=EscalationStore(),
    )

    async def run() -> list[TurnEvent]:
        return [event async for event in run_turn(conv, text, deps)]

    return asyncio.run(run())


def spoken(events: list[TurnEvent]) -> str:
    return " ".join(e.text or "" for e in events if e.kind == "sentence")


def test_declaring_account_is_remembered_and_not_misunderstood() -> None:
    conv, knowledge = conversation(), Knowledge()
    events = say(conv, knowledge, "moje konto to konto dla młodych")
    assert conv.product_id == MLODZI
    assert "Konto dla Młodych" in spoken(events)
    assert "nie zrozum" not in spoken(events).lower()
    assert conv.misunderstanding_count == 0
    assert knowledge.queries == []  # deklaracja nie jest pytaniem do wiedzy


def test_fee_question_after_declaration_targets_declared_account() -> None:
    conv, knowledge = conversation(), Knowledge()
    say(conv, knowledge, "moje konto to konto dla młodych")
    say(conv, knowledge, "ile kosztuje przelew krajowy")
    query = knowledge.queries[0]  # kolejne: stałe zapytania i wariant bez produktu
    assert "PKO Konto dla Młodych" in query and "przelew krajowy" in query
    assert "walutow" not in query.lower()


def test_fee_question_without_product_asks_instead_of_searching() -> None:
    conv, knowledge = conversation(), Knowledge()
    events = say(conv, knowledge, "ile kosztuje przelew krajowy")
    assert "którego konta lub karty" in spoken(events)
    assert knowledge.queries == []
    assert conv.product_id is None


def test_product_clarification_then_declaration_allows_scoped_fee_question() -> None:
    conv, knowledge = conversation(), Knowledge()

    def primary() -> list[str]:  # bez drugiego, stałego zapytania o dowód opłaty
        return [q for q in knowledge.queries if "młodych" in q.lower() and "przelew krajowy" in q]

    say(conv, knowledge, "ile kosztuje przelew krajowy")
    assert knowledge.queries == []
    say(conv, knowledge, "moje konto to konto dla młodych")
    assert conv.product_id == MLODZI
    assert len(primary()) == 1 and "przelew krajowy" in primary()[0]
    events = say(conv, knowledge, "ile kosztuje przelew krajowy")
    assert len(primary()) == 2
    query = primary()[-1]
    assert "PKO Konto dla Młodych" in query and "przelew krajowy" in query
    assert events[-1].classification is not None
    assert not events[-1].classification.clarification_needed


def test_declaration_with_question_in_one_turn_searches_that_product() -> None:
    conv, knowledge = conversation(), Knowledge()
    say(conv, knowledge, "mam konto dla młodych, ile kosztuje przelew")
    assert conv.product_id == MLODZI
    assert "konto dla młodych" in knowledge.queries[0].lower()


def test_two_different_products_in_one_utterance_set_nothing() -> None:
    assert products.detect("konto dla młodych czy konto walutowe?") is None


def test_later_declaration_replaces_earlier_product() -> None:
    conv, knowledge = conversation(), Knowledge()
    say(conv, knowledge, "moje konto to konto dla młodych")
    say(conv, knowledge, "moje konto to konto za zero")
    assert conv.product_id == "pko_konto_za_zero"


def test_hits_from_other_tariffs_are_dropped_when_product_document_present() -> None:
    other = Hit("d-other", "walutowe", "przelew walutowy", "§1", 0.9)
    own = Hit("d-own", "06-dzial-i", "Tabela nr 5. przelew krajowy 0 zł", "TOiP, s. 2", 0.8)
    conv, knowledge = conversation(), Knowledge([other, own])
    say(conv, knowledge, "moje konto to konto dla młodych")
    events = say(conv, knowledge, "ile kosztuje przelew krajowy")
    assert [h.doc_id for h in events[-1].citations] == ["d-own"]


def test_login_channel_alias_does_not_become_account_product() -> None:
    assert products.detect("nie mogę się zalogować do aplikacji mobilnej") is None


def test_fixture_matches_catalog(tmp_path: Path) -> None:
    catalog = Path(__file__).parents[3] / "docs" / "products-catalog.md"
    text = catalog.read_text(encoding="utf-8")
    for product_id in products.PRODUCTS:
        assert f"### `{product_id}`" in text
    assert len(products.PRODUCTS) == 35


def test_query_already_naming_product_is_not_duplicated() -> None:
    product = products.PRODUCTS[MLODZI]
    query = products.augment_query("Opłata za przelew — PKO Konto dla Młodych", product)
    assert query.count("PKO Konto dla Młodych") == 1 and "tabela 5" in query


def test_catalog_signal_never_sets_product() -> None:
    """D-106: „euro” to podpowiedź w dopytaniu, nie produkt sesji."""
    assert products.detect("ile kosztuje przelew w euro") is None
