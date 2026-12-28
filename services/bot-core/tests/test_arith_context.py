"""P1 (rozmowa 02c1a030…): bot nie liczy prostych kwot i gubi kontekst (D-163).

Oczekiwania wg decyzji właściciela, nie wg implementacji: rachunek na stawkach z dokumentów
(3 × 10 zł = 30 zł) jest dozwolony; przejęzyczenie sprzeczne z kontekstem nie kończy się
„nie mam informacji”; „i nie umiesz tego policzyć?” to dopytanie; rewrite nie dokleja produktu
z innego tematu do pytania ogólnego, a dopytanie z #327 („a jakie to są kwoty?”) działa jak dotąd.
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from bot_core.grounding import ungrounded_numbers
from bot_core.knowledge import Hit, SearchResult

from .test_bot_core_answer import answerer
from .test_product_drift import BOT_ANSWER, PLATINUM, _conversation, _say
from .test_query_rewrite import FakeRewriter, _rewriter

TABLE = Hit(
    "toip-kz",
    "Tabela nr 1 PKO Konto za Zero",
    "Wypłata kartą w kraju w bankomatach innych niż PKO BP: 10 zł za operację. "
    "Wypłata BLIK w kraju w bankomatach innych niż PKO BP: 0 zł.",
    "poz. 12",
    1,
)
RATE = "Wypłata kartą kosztuje 10 zł."
FREE_LIMIT = "Pierwsze 5 wypłat w miesiącu: 0 zł, każda kolejna 10 zł."
LAST_ANSWER = (
    "Dla PKO Konto za Zero wypłata kartą w innych bankomatach w kraju to 10 zł za operację, "
    "a BLIK 0 zł."
)


def _numbers(sentences: list[str], doc: str, said: str) -> set[Any]:
    return ungrounded_numbers(sentences, [doc], counts_from=said)


# --- 1. rachunek na stawkach z dokumentów -------------------------------------------------------


def test_three_withdrawals_times_the_documented_rate_is_allowed() -> None:
    answer = ["Zakładam wypłaty kartą w jednym miesiącu: 3 × 10 zł = 30 zł."]
    assert _numbers(answer, TABLE.text, "ile zapłacę za 3 wypłaty") == set()


def test_sum_of_two_documented_rates_is_allowed() -> None:
    doc = "Przelew SEPA 5 zł, Express Elixir 10 zł."
    assert _numbers(["Razem 15 zł."], doc, "ile za oba?") == set()


def test_free_limit_from_the_document_reduces_the_paid_operations() -> None:
    answer = ["Pierwsze 5 wypłat jest za 0 zł, za pozostałe 3 zapłacisz 3 × 10 zł = 30 zł."]
    assert _numbers(answer, FREE_LIMIT, "8 wypłat w miesiącu") == set()


def test_an_invented_total_is_still_rejected() -> None:
    assert _numbers(["Zapłacisz 45 zł."], TABLE.text, "ile za 3 wypłaty") == {45}


def test_a_number_from_the_question_is_not_a_confirmation_of_a_fee() -> None:
    """Abuse: „czy opłata to 7 zł?” nie może wrócić jako potwierdzenie kwoty."""
    assert _numbers(["Tak, opłata to 7 zł."], TABLE.text, "czy opłata to 7 zł?") == {7}


def test_the_count_alone_is_not_grounded_without_a_computed_result() -> None:
    assert _numbers(["Zapłacisz 3 zł."], TABLE.text, "3 wypłaty") == {3}


def test_model_answer_with_a_computed_total_reaches_the_client() -> None:
    requests: list[dict[str, Any]] = []
    model = answerer(
        {
            "sentences": ["Zakładam wypłaty kartą w jednym miesiącu: 3 × 10 zł = 30 zł."],
            "sources": [0],
        },
        requests,
    )
    reply = model.answer(
        SearchResult("ok", [TABLE]),
        "ile zapłacę za 3 wypłaty z bankomatu",
        history=json.dumps({"klient": "ile za wypłatę", "bot": LAST_ANSWER}, ensure_ascii=False),
    )
    assert "30 zł" in reply.sentences[0]
    assert reply.citations == [TABLE]


def test_answer_rules_allow_simple_arithmetic_and_name_the_assumption() -> None:
    from bot_core.prompts import with_answer_rules

    rules = with_answer_rules("", "text")
    assert "nie licz sum" not in rules
    assert "pomnóż lub zsumuj" in rules and "założenie" in rules


# --- 2. przejęzyczenie: model dostaje też pytanie uzupełnione o kontekst --------------------------


def test_answerer_also_sees_the_rewritten_question_not_only_the_slip_of_the_tongue() -> None:
    text = "ile zapłacę za 3 przelewy w koncie za zero w innych bankomatach w kraju"
    rewritten = "Ile wynosi opłata za wypłatę z bankomatu w kraju w PKO Konto za Zero?"
    conversation = _conversation(
        ("user", "ile kosztuje wypłata z bankomatu?"), ("bot", LAST_ANSWER), product_id=None
    )
    _, spy, _ = _say(
        conversation,
        text,
        intent="fees_question",
        rewriter=FakeRewriter({text.lower(): rewritten}),
    )
    assert spy.questions and text in spy.questions[0]
    assert rewritten in spy.questions[0]


def test_answer_rules_forbid_abstaining_on_an_obvious_slip_when_documents_match() -> None:
    from bot_core.prompts import with_answer_rules

    rules = with_answer_rules("", "text")
    assert "przejęzyczenie" in rules and "Zakładam, że chodzi o" in rules


# --- 3. krótki follow-up „policz” nie jest „nie zrozumiałem” -------------------------------------


@pytest.mark.parametrize(
    "text", ["i nie umiesz tego policzyć?", "a ile to razem?", "policz", "to ile to łącznie?"]
)
def test_short_calculation_follow_up_goes_to_knowledge_with_the_previous_answer(text: str) -> None:
    conversation = _conversation(("user", "no chodziło o wypłatę"), ("bot", LAST_ANSWER))
    conversation.turns[-1].knowledge_answer = {"sentences": [LAST_ANSWER]}
    ragger, spy, events = _say(conversation, text, rewriter=FakeRewriter({}))
    said = " ".join(e.text or "" for e in events if e.kind == "sentence")
    assert ragger.calls, "dopytanie o rachunek ma trafić do wiedzy"
    assert "nie zrozumiał" not in said.casefold()
    assert spy.questions


def test_calculation_word_without_a_previous_answer_is_still_unclear() -> None:
    conversation = _conversation(("user", "cześć"), ("bot", "Dzień dobry, w czym pomóc?"))
    ragger, _, _ = _say(conversation, "i nie umiesz tego policzyć?")
    assert not ragger.calls


# --- 4. rewrite nie dokleja produktu z poprzedniego tematu ---------------------------------------


def test_general_question_does_not_inherit_the_product_from_the_previous_topic() -> None:
    rewriter = _rewriter("Ile kosztuje wypłata z bankomatu w karcie PKO Mastercard Platinum?")
    context = [("user", "polisa"), ("bot", BOT_ANSWER)]
    assert rewriter.rewrite_checked("ile kosztuje wypłata z bankomatu?", context, None) == (
        None,
        "invented_product",
    )


def test_follow_up_with_a_pronoun_still_inherits_the_product_the_bot_just_named() -> None:
    """Regresja #327: „A jakie to są kwoty?” dotyczy produktu z ostatniej odpowiedzi."""
    rewriter = _rewriter("Jakie są kwoty ubezpieczenia karty PKO Mastercard Platinum?")
    context = [("user", "narty w Austrii"), ("bot", BOT_ANSWER)]
    query, reason = rewriter.rewrite_checked("A jakie to są kwoty?", context, None)
    assert reason is None and query and "Platinum" in query


def test_session_product_confirmed_by_the_client_is_kept_for_general_follow_ups() -> None:
    """Regresja #327 (bot_named_confirmed): produkt sesji nadal wolno wymienić."""
    from bot_core import products

    rewriter = _rewriter("Ile kosztuje wypłata z bankomatu w PKO Mastercard Platinum?")
    product = products.PRODUCTS[PLATINUM]
    query, reason = rewriter.rewrite_checked(
        "ile kosztuje wypłata z bankomatu?", [("bot", BOT_ANSWER)], product
    )
    assert reason is None and query
