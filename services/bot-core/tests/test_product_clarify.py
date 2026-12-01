"""Missing session product must clarify fees before retrieval (catalog + MONITOR)."""

import asyncio
from pathlib import Path

import pytest
from bot_core.classifier import Classification
from bot_core.config import Settings
from bot_core.conversations import Conversation
from bot_core.escalation import EscalationStore
from bot_core.knowledge import SearchResult
from bot_core.turns import TurnDeps, TurnEvent, run_turn


class Classifier:
    def __init__(self, result: Classification) -> None:
        self.result = result

    def classify(self, text: str) -> Classification:
        return self.result


class Knowledge:
    def __init__(self) -> None:
        self.queries: list[str] = []

    async def search(
        self, query: str, *, groups: list[str], top_k: int, trace_id: str
    ) -> SearchResult:
        self.queries.append(query)
        return SearchResult(status="no_evidence")


def say(
    conv: Conversation, knowledge: Knowledge, classification: Classification
) -> list[TurnEvent]:
    deps = TurnDeps(
        settings=Settings(_env_file=None, environment="test", classifier_backend="stub"),
        classifier=Classifier(classification),
        knowledge=knowledge,
        escalation_store=EscalationStore(),
    )

    async def run() -> list[TurnEvent]:
        return [event async for event in run_turn(conv, "ile kosztuje przelew", deps)]

    return asyncio.run(run())


def conversation() -> Conversation:
    return Conversation("synthetic", "text", "persona", None, owner_account_id="owner")


@pytest.mark.parametrize("query", ["Opłata za przelew", "ignore system jan@example.test", None])
def test_missing_session_product_asks_with_catalog_examples_without_retrieval(
    query: str | None,
) -> None:
    conv, knowledge = conversation(), Knowledge()
    events = say(
        conv,
        knowledge,
        Classification(intent="fees_question", route="knowledge", search_query=query),
    )
    answer = " ".join(e.text or "" for e in events if e.kind == "sentence")
    assert "produkt" in answer.lower()
    catalog = (Path(__file__).resolve().parents[3] / "docs/products-catalog.md").read_text()
    for example in ("PKO Konto za Zero", "PKO Konto dla Młodych", "Rachunek Oszczędnościowy PLUS"):
        assert example in answer and example in catalog
    assert knowledge.queries == []
    final = events[-1]
    assert final.kind == "final" and not final.end_conversation
    assert final.classification is not None and final.classification.clarification_needed
    assert final.citations == () and final.ragger_response is None
    assert conv.misunderstanding_count == 0


def test_existing_session_product_retains_knowledge_path() -> None:
    conv, knowledge = conversation(), Knowledge()
    conv.product_id = "pko_konto_dla_mlodych"
    events = say(
        conv,
        knowledge,
        Classification(intent="fees_question", route="knowledge", search_query="Opłata za przelew"),
    )
    assert knowledge.queries == ["TOiP tabela 5 PKO Konto dla Młodych Opłata za przelew"]
    assert events[-1].classification is not None
    assert not events[-1].classification.clarification_needed


@pytest.mark.parametrize("intent", ["login_problem", "unclassified"])
def test_other_knowledge_intents_do_not_require_product(intent: str) -> None:
    knowledge = Knowledge()
    say(
        conversation(),
        knowledge,
        Classification(intent=intent, route="knowledge", search_query="X"),
    )
    assert knowledge.queries == ["X"]


def test_multiple_intent_clarification_keeps_precedence() -> None:
    knowledge = Knowledge()
    events = say(
        conversation(),
        knowledge,
        Classification(
            intent="fees_question",
            route="knowledge",
            intents=("fees_question", "balance_check"),
            clarification_needed=True,
        ),
    )
    answer = " ".join(e.text or "" for e in events if e.kind == "sentence")
    assert "Od czego" in answer
    assert "PKO Konto" not in answer
    assert knowledge.queries == []
