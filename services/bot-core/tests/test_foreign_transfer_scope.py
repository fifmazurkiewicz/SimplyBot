"""P1: produkt nie może ukryć ogólnego TOiP z jedyną stawką za czynność."""

import asyncio
from typing import Any, Literal

import pytest
from bot_core.classifier import Classification
from bot_core.config import Settings
from bot_core.conversations import Conversation
from bot_core.escalation.store import EscalationStore
from bot_core.knowledge import Hit, SearchResult
from bot_core.responder import Reply
from bot_core.turns import FEES_SEARCH_K, TurnDeps, TurnEvent, run_turn

from .test_h1_toipa_parity import Ragger, Scripted, hit

KONTO_ZERO_REFERENCE = hit(
    "adebaa01",
    "02-dzial-i-pko-konto-za-zero",
    "Prowadzenie konta 0 zł. Pozostałe przelewy zagraniczne/walutowe — zgodnie z Częścią VII.",
    2,
    0.72,
)
GENERAL_FOREIGN_TRANSFER = hit(
    "f1af967d",
    "38-czesc-vii-przelewy-zagraniczne-walutowe",
    "Realizacja polecenia przelewu zagranicznego/walutowego: "
    "standard w bankowości elektronicznej 25 zł, w oddziale 50 zł.",
    1,
    0.62,
)


class Answerer:
    def __init__(self) -> None:
        self.seen: list[Hit] = []

    def answer(self, result: SearchResult, _question: str, **_: Any) -> Reply:
        self.seen = list(result.hits)
        top = result.hits[0]
        return Reply(sentences=["Przelew kosztuje 25 zł."], citations=[top])


def _talk(
    channel: Literal["text", "voice"],
) -> tuple[list[TurnEvent], Ragger, Answerer, Conversation]:
    classification = Classification(
        intent="fees_question",
        route="knowledge",
        confidence=0.95,
        search_query="Opłata za przelew za granicą",
        slots={"fee_topic": "transfer", "fee_detail": "abroad"},
    )
    conversation = Conversation("foreign", channel, "persona", None, owner_account_id="owner")
    conversation.product_id = "pko_konto_za_zero"
    ragger = Ragger([KONTO_ZERO_REFERENCE, GENERAL_FOREIGN_TRANSFER])
    answerer = Answerer()
    deps = TurnDeps(
        settings=Settings(_env_file=None, environment="test", classifier_backend="stub"),
        classifier=Scripted(classification),
        knowledge=ragger,
        escalation_store=EscalationStore(),
        answerer=answerer,  # type: ignore[arg-type]
    )

    async def go() -> list[TurnEvent]:
        return [event async for event in run_turn(conversation, "Ile kosztuje przelew?", deps)]

    return asyncio.run(go()), ragger, answerer, conversation


@pytest.mark.parametrize("channel", ["text", "voice"])
def test_general_tariff_with_rate_survives_when_product_document_only_refers_to_it(
    channel: Literal["text", "voice"],
) -> None:
    events, ragger, answerer, conversation = _talk(channel)

    assert conversation.product_id == "pko_konto_za_zero"
    assert ragger.calls[0][1] == FEES_SEARCH_K
    assert answerer.seen == [GENERAL_FOREIGN_TRANSFER]
    spoken = " ".join(event.text or "" for event in events if event.kind == "sentence")
    assert "ogól" in spoken.lower() and "PKO Konto za Zero" in spoken
    final = events[-1]
    assert final.end_conversation is False
    assert final.citations == (GENERAL_FOREIGN_TRANSFER,)
    debug = conversation.turns[-1].debug_trace
    assert debug is not None
    response = debug["ragger"]["response"]
    assert [hit["title"] for hit in response["hits"]] == [
        KONTO_ZERO_REFERENCE.title,
        GENERAL_FOREIGN_TRANSFER.title,
    ]
    assert [hit["title"] for hit in response["filtered_hits"]] == [GENERAL_FOREIGN_TRANSFER.title]
