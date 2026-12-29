"""D-106 pkt 5 i 7: odpowiedź wypełnia pending; Debug pokazuje źródło produktu i powód."""

import asyncio
from typing import Any

from bot_core.classifier import Classification
from bot_core.config import Settings
from bot_core.conversations import Conversation
from bot_core.escalation import EscalationStore
from bot_core.knowledge import Hit, SearchResult
from bot_core.responder import Reply
from bot_core.turns import TurnDeps, run_turn

PROWADZENIE = Hit(
    "adebaa01-0000",
    "02-dzial-i-pko-konto-za-zero",
    "| 1. | Prowadzenie konta | 0 zł |",
    "s. 1",
    1.0,
)


class Classifier:
    """Pełne pytanie = opłaty z danym slotem; krótka wypowiedź bez kontekstu = niejasna."""

    def __init__(self, slots: dict[str, Any]) -> None:
        self.slots = slots

    def classify(self, text: str) -> Classification:
        if len(text.split()) <= 3:
            return Classification(intent="unclear", route="meta", confidence=0.8)
        return Classification(
            intent="fees_question", route="knowledge", search_query=text, slots=dict(self.slots)
        )


class Knowledge:
    def __init__(self, hits: list[Hit]) -> None:
        self.hits = hits

    async def search(
        self, query: str, *, groups: list[str], top_k: int, trace_id: str
    ) -> SearchResult:
        return SearchResult(status="ok", hits=self.hits)


class Answerer:
    def answer(self, result: SearchResult, question: str, **_: object) -> Reply:
        return Reply(sentences=["0 zł."], citations=list(result.hits[:1]))


def dialog(slots: dict[str, Any], hits: list[Hit] | None = None) -> tuple[Conversation, Any]:
    conv = Conversation("c1", "text", "persona", None, owner_account_id="owner")
    deps = TurnDeps(
        settings=Settings(_env_file=None, environment="test", classifier_backend="stub"),
        classifier=Classifier(slots),
        knowledge=Knowledge(hits if hits is not None else [PROWADZENIE]),
        escalation_store=EscalationStore(),
        answerer=Answerer(),  # type: ignore[arg-type]
    )

    def say(text: str) -> dict[str, Any]:
        async def run() -> None:
            async for _ in run_turn(conv, text, deps):
                pass

        asyncio.run(run())
        debug = conv.turns[-1].debug_trace
        assert debug is not None
        return debug

    return conv, say


def test_debug_shows_explicit_product_source() -> None:
    conv, say = dialog({"fee_topic": "card", "fee_detail": "currency_conversion"})

    debug = say("ile płacę za prowadzenie Konta za Zero?")

    assert debug["product"]["session_product_id"] == "pko_konto_za_zero"
    assert debug["product"]["source"]["kind"] == "explicit_utterance"
    assert debug["product"]["mentioned"] == [] and debug["outcome"]["clarify_reason"] is None


def test_debug_shows_two_mentioned_products_and_ambiguity_reason() -> None:
    _, say = dialog({"fee_topic": "atm"})

    debug = say("ile kosztuje bankomat kartą debetową do Konta za Zero?")

    assert debug["product"]["session_product_id"] is None and debug["product"]["source"] is None
    assert debug["product"]["mentioned"] == ["pko_konto_za_zero", "karty_debetowe_toip"]
    assert debug["outcome"]["reason"] == "clarify"
    assert debug["outcome"]["clarify_reason"] == "product_ambiguous"


def test_fee_differing_per_product_is_left_to_the_model_not_a_gate() -> None:
    _, say = dialog({"fee_topic": "atm", "fee_detail": "abroad"})

    debug = say("ile kosztuje wypłata z bankomatu za granicą?")

    assert debug["product"]["session_product_id"] is None
    assert debug["outcome"]["clarify_reason"] is None
    assert debug["outcome"]["reason"] == "answer_with_citation"


def test_debug_shows_signal_only_as_hint() -> None:
    conv, say = dialog(
        {
            "fee_topic": "card",
            "fee_detail": "currency_conversion",
            "product_hint": "rachunek_walutowy_toip",
        }
    )

    debug = say("ile kosztuje prowadzenie konta w euro?")

    assert conv.product_id is None
    assert debug["product"]["hint"] == "rachunek_walutowy_toip"
    assert debug["outcome"]["clarify_reason"] == "product_missing"


def test_product_answer_fills_pending_question_and_debug_marks_it() -> None:
    conv, say = dialog({"fee_topic": "card", "fee_detail": "currency_conversion"})
    first = say("ile płacę za prowadzenie konta miesięcznie?")
    assert first["outcome"]["clarify_reason"] == "product_missing"
    assert conv.pending_clarification is not None

    second = say("Konto za Zero")

    assert second["product"]["answered_pending"] is True
    assert second["product"]["session_product_id"] == "pko_konto_za_zero"
    assert second["outcome"]["reason"] == "answer_with_citation"
    assert conv.pending_clarification is None
