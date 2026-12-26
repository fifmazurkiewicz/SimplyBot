"""P1 (rozmowa e348ce97…): bot gubi produkt i wariant w rozmowie głosowej.

Zachowanie wg zgłoszenia i D-138 (nie mieszamy produktów), nie wg implementacji:
produkt, który bot nazwał, a klient potwierdził, zostaje produktem sesji; krótkie dopytania
szukają w jego dokumentach; „Austria” to wariant „za granicą”; „jakie to są kwoty?” po
odpowiedzi merytorycznej nie jest niezrozumiałe.
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from bot_core import products
from bot_core.classifier import Classification
from bot_core.config import Settings
from bot_core.conversations import Conversation, StoredTurn
from bot_core.escalation.store import EscalationStore
from bot_core.responder import Reply
from bot_core.turns import TurnDeps, run_turn

from .decisions_fake import classified
from .test_h1_toipa_parity import PROWADZENIE_ROR, Ragger, Scripted
from .test_query_rewrite import FakeRewriter, _rewriter

PLATINUM = "karta_kredytowa_mastercard_platinum"
BOT_ANSWER = (
    "Karta PKO Mastercard Platinum ma ubezpieczenie podróżne, w tym sporty zimowe w Austrii. "
    "Chcesz poznać kwoty?"
)


class Spy:
    """Odpowiadacz zapisujący pytanie, które dostaje model."""

    def __init__(self) -> None:
        self.questions: list[str] = []

    def answer(self, result: Any, query: str, **kwargs: Any) -> Reply:
        self.questions.append(query)
        return Reply(sentences=["ok"], citations=list(result.hits[:1]))


def _conversation(*turns: tuple[str, str], product_id: str | None = None) -> Conversation:
    conversation = Conversation("drift", "voice", "persona", None, owner_account_id="owner")
    conversation.product_id = product_id
    conversation.turns = [StoredTurn(role, text) for role, text in turns]  # type: ignore[arg-type]
    return conversation


def _say(
    conversation: Conversation,
    text: str,
    *,
    intent: str = "unclear",
    rewriter: Any = None,
    ragger: Ragger | None = None,
) -> tuple[Ragger, Spy, list[Any]]:
    ragger = ragger or Ragger([PROWADZENIE_ROR])
    spy = Spy()
    deps = TurnDeps(
        settings=Settings(_env_file=None, environment="test", classifier_backend="stub"),
        classifier=Scripted(classified(text, intent)),
        knowledge=ragger,
        escalation_store=EscalationStore(),
        answerer=spy,  # type: ignore[arg-type]
        query_rewriter=rewriter,
    )

    async def go() -> list[Any]:
        return [e async for e in run_turn(conversation, text, deps)]

    return ragger, spy, asyncio.run(go())


# --- 1. produkt nazwany przez bota i potwierdzony przez klienta ---------------------------------


def test_product_named_by_the_bot_and_confirmed_by_the_client_becomes_the_session_product() -> None:
    conversation = _conversation(
        ("user", "mam polisę do karty kredytowej, jadę na narty do Austrii"), ("bot", BOT_ANSWER)
    )
    _say(conversation, "O właśnie, taką kartę mam. A jakie to są kwoty?")
    assert conversation.product_id == PLATINUM
    assert conversation.product_source is not None
    assert conversation.product_source["kind"] == "bot_named_confirmed"


@pytest.mark.parametrize("text", ["Ile kosztuje przelew?", "A jakie to są kwoty?", "nie mam"])
def test_product_named_by_the_bot_is_not_adopted_without_a_confirmation(text: str) -> None:
    conversation = _conversation(("user", "narty w Austrii"), ("bot", BOT_ANSWER))
    _say(conversation, text)
    assert conversation.product_id is None


def test_confirmation_does_not_pick_a_product_when_the_bot_named_two() -> None:
    answer = "Mam kartę PKO Mastercard Platinum i PKO Visa Infinite. Która jest Twoja?"
    conversation = _conversation(("user", "polisa do karty"), ("bot", answer))
    _say(conversation, "tak, taką kartę mam")
    assert conversation.product_id is None


def test_rewrite_with_the_product_from_the_last_bot_answer_is_not_invented() -> None:
    rewriter = _rewriter("Jakie są kwoty ubezpieczenia karty PKO Mastercard Platinum?")
    context = [("user", "narty w Austrii"), ("bot", BOT_ANSWER)]
    query, reason = rewriter.rewrite_checked("A jakie to są kwoty?", context, None)
    assert (query, reason) == ("Jakie są kwoty ubezpieczenia karty PKO Mastercard Platinum?", None)


def test_rewrite_still_rejects_a_product_nobody_in_the_conversation_named() -> None:
    rewriter = _rewriter("Jakie są kwoty w PKO Konto dla Młodych?")
    context = [("user", "narty w Austrii"), ("bot", BOT_ANSWER)]
    assert rewriter.rewrite_checked("A jakie to są kwoty?", context, None) == (
        None,
        "invented_product",
    )


def test_rewrite_ignores_a_product_only_an_older_bot_answer_named() -> None:
    older = [("bot", BOT_ANSWER), ("user", "dzięki"), ("bot", "Proszę bardzo.")]
    rewriter = _rewriter("Ile kosztuje przelew w karcie PKO Mastercard Platinum?")
    assert rewriter.rewrite_checked("ile kosztuje przelew", older, None) == (
        None,
        "invented_product",
    )


# --- 2. krótkie dopytania zostają przy produkcie ------------------------------------------------


@pytest.mark.parametrize("text", ["To pokaż wszystkie warianty i zakresy.", "A jakie to są kwoty?"])
def test_short_follow_up_searches_the_confirmed_product_not_an_unrelated_one(text: str) -> None:
    conversation = _conversation(
        ("user", "mam polisę do karty, narty"), ("bot", BOT_ANSWER), product_id=PLATINUM
    )
    ragger, _, _ = _say(conversation, text, intent="banking_general", rewriter=FakeRewriter({}))
    assert "Mastercard Platinum" in ragger.calls[0][0]
    assert conversation.product_id == PLATINUM


# --- 3. wariant geograficzny z rozmowy ----------------------------------------------------------


def test_trip_abroad_from_the_conversation_reaches_the_search_and_the_answerer() -> None:
    conversation = _conversation(
        ("user", "mam polisę do karty kredytowej, jadę na narty do Austrii"),
        ("bot", BOT_ANSWER),
        product_id=PLATINUM,
    )
    ragger, spy, _ = _say(
        conversation, "jakie to są kwoty?", intent="banking_general", rewriter=FakeRewriter({})
    )
    assert "za granicą" in ragger.calls[0][0]
    assert spy.questions[0] is not None and "za granicą" in spy.questions[0]


def test_rewritten_query_keeps_the_abroad_variant() -> None:
    conversation = _conversation(
        ("user", "jadę na narty do Austrii"), ("bot", BOT_ANSWER), product_id=PLATINUM
    )
    rewriter = FakeRewriter(
        {"jakie to są kwoty?": "Jakie są kwoty ubezpieczenia karty PKO Mastercard Platinum?"}
    )
    ragger, _, _ = _say(
        conversation, "jakie to są kwoty?", intent="banking_general", rewriter=rewriter
    )
    assert "za granicą" in ragger.calls[0][0]


def test_no_variant_is_added_when_the_client_never_mentioned_a_trip_abroad() -> None:
    conversation = _conversation(
        ("user", "mam polisę do karty, narty w Polsce"), ("bot", BOT_ANSWER), product_id=PLATINUM
    )
    ragger, spy, _ = _say(
        conversation, "jakie to są kwoty?", intent="banking_general", rewriter=FakeRewriter({})
    )
    assert "za granic" not in ragger.calls[0][0]
    assert "za granic" not in (spy.questions[0] or "")


def test_answer_rules_ask_to_name_which_variant_the_amounts_belong_to() -> None:
    from bot_core.prompts import load_prompt  # noqa: PLC0415

    rules = load_prompt("answer_rules.txt")
    assert "w Polsce" in rules and "za granicą" in rules


# --- 4. „jakie to są kwoty?” po odpowiedzi merytorycznej ---------------------------------------


def test_amount_follow_up_after_a_knowledge_answer_is_not_unclear() -> None:
    conversation = _conversation(("user", "narty w Austrii"), ("bot", BOT_ANSWER))
    conversation.turns[-1].citations = ()
    conversation.turns[-1].knowledge_answer = {"sentences": [BOT_ANSWER]}
    ragger, _, events = _say(conversation, "A jakie to są kwoty?", rewriter=FakeRewriter({}))
    assert ragger.calls, "pytanie dopytujące powinno trafić do wyszukiwania"
    said = " ".join(e.text or "" for e in events if e.kind == "sentence")
    assert "nie zrozumiał" not in said.casefold() and "nie dosłysz" not in said.casefold()


def test_unclear_without_a_previous_knowledge_answer_is_still_unclear() -> None:
    conversation = _conversation(("user", "cześć"), ("bot", "Dzień dobry, w czym pomóc?"))
    ragger, _, _ = _say(conversation, "A jakie to są kwoty?")
    assert not ragger.calls


def test_catalog_has_the_platinum_card() -> None:
    assert PLATINUM in products.PRODUCTS
    assert isinstance(Scripted(classified("x", "unclear")).classification, Classification)
