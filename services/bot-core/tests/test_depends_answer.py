"""P1 (rozmowy d4b19aa7…, add9771c…): odpowiedź warunkowa „to zależy” zamiast dopytania (D-164).

Oczekiwania wg decyzji właściciela, nie wg implementacji: kwoty i warianty od razu, jedno pytanie
na końcu; temat jasny → wyszukiwanie; brak w dokumentach nazwany wprost; rachunek procentowy od
kwoty klienta dozwolony; fakty z rozmowy nie idą do wyszukiwarki; tabele z okresem obowiązywania
to nie sprzeczność. Bez płatnych wywołań.
"""

from __future__ import annotations

from typing import Any

import pytest
from bot_core.answer import _RETRACTION
from bot_core.classifier import Classification
from bot_core.grounding import ungrounded_numbers
from bot_core.knowledge import Hit, SearchResult
from bot_core.prompts import with_answer_rules

from .test_arith_context import LAST_ANSWER
from .test_bot_core_answer import answerer
from .test_product_clarify import conversation, llm_turn
from .test_product_drift import _conversation, _say
from .test_query_rewrite import FakeRewriter

ATM_ABROAD = (
    "Karta Bursztyn Plus: dwie pierwsze wypłaty z bankomatów za granicą w miesiącu 0,00 zł, "
    "kolejne: prowizja 1,90%, nie mniej niż 5,00 zł."
)
SAID = (
    "Mam Kartę Bursztyn Plus i w tym miesiącu wypłacę za granicą 3 razy po 1 000 zł. Ile zapłacę?"
)
FEE_ANSWER = (
    "Za 3 wypłaty po 1 000 zł zapłacisz łącznie 19,00 zł "
    "(2 × 0,00 zł = 0,00 zł, trzecia: 1,90% z 1 000 zł = 19,00 zł)."
)


def _said(events: list[Any]) -> str:
    return " ".join(e.text or "" for e in events if e.kind == "sentence")


# --- 3. procent od kwoty klienta, minimum, suma ---


def test_percentage_of_the_clients_amount_is_an_allowed_calculation() -> None:
    assert ungrounded_numbers([FEE_ANSWER], [ATM_ABROAD], counts_from=SAID) == set()


def test_percentage_below_the_minimum_uses_the_documented_minimum() -> None:
    doc = "Prowizja 4%, nie mniej niż 10 zł."
    answer = ["4% z 150 zł to 6 zł, więc obowiązuje minimum 10 zł."]
    assert ungrounded_numbers(answer, [doc], counts_from="wypłacę 150 zł") == set()


def test_an_invented_percentage_result_is_still_rejected() -> None:
    answer = ["Za 3 wypłaty po 1 000 zł zapłacisz 37,00 zł."]
    assert ungrounded_numbers(answer, [ATM_ABROAD], counts_from=SAID) == {37}


def test_a_percentage_without_the_clients_amount_is_not_grounded() -> None:
    assert ungrounded_numbers(["To 19,00 zł."], [ATM_ABROAD], counts_from="ile zapłacę?") == {19}


def test_the_model_computation_of_the_bursztyn_plus_case_reaches_the_client() -> None:
    hit = Hit("g", "Przewodnik Banku Kwarcowa Przystań", ATM_ABROAD, "s. 12", 1)
    model = answerer({"sentences": [FEE_ANSWER], "sources": [0]}, [])
    reply = model.answer(SearchResult("ok", [hit]), SAID)
    assert reply.sentences == [FEE_ANSWER] and reply.citations == [hit]


def test_retraction_after_streamed_sentences_does_not_contradict_them() -> None:
    assert "Przepraszam" not in _RETRACTION and "konsultant" in _RETRACTION


# --- 1. duplikat karty: wyszukiwanie zamiast „którego konta” ---


@pytest.mark.parametrize("slots", [{"fee_topic": "card_replacement"}, {"fee_topic": "account"}, {}])
def test_fee_question_without_a_known_product_retrieves_and_lets_the_model_list_variants(
    slots: dict[str, str | int],
) -> None:
    classification = Classification(
        intent="fees_question", route="knowledge", search_query="Opłata", slots=slots
    )
    events, knowledge, model = llm_turn(
        conversation(), classification, "Ile kosztuje duplikat karty?"
    )
    assert knowledge.queries and model.calls == 1
    assert "którego konta lub karty" not in _said(events)


def test_answer_rules_ask_for_conditional_answer_with_one_closing_question() -> None:
    rules = with_answer_rules("", "text")
    assert "To zależy od" in rules and "jedno krótkie pytanie" in rules


# --- 2. kantor: brak w dokumentach nazwany wprost ---


def test_model_decline_names_the_missing_topic_and_offers_a_consultant() -> None:
    model = answerer({"sentences": [], "sources": [], "missing_topic": "kantorze internetowym"}, [])
    reply = model.answer(
        SearchResult("ok", [Hit("g", "Taryfa", "Przelew 5 zł.", "s. 1", 1)]),
        "ile kosztuje wymiana waluty w kantorze internetowym?",
    )
    assert reply.sentences[0] == "Nie mam informacji o kantorze internetowym w dokumentach banku."
    assert "konsultant" in reply.sentences[1]


@pytest.mark.parametrize("topic", ["", "https://x.pl", "kantor [telefon]", "plan 500 zł"])
def test_unsafe_or_empty_missing_topic_falls_back_to_the_standard_decline(topic: str) -> None:
    model = answerer({"sentences": [], "sources": [], "missing_topic": topic}, [])
    reply = model.answer(
        SearchResult("ok", [Hit("g", "Taryfa", "Przelew 5 zł.", "s. 1", 1)]), "pytanie"
    )
    assert reply.sentences[0] == "Nie mam tej informacji w dokumentach banku."


# --- A. produkt nazwany przez klienta (katalog PKO go nie zna) ---


def test_named_unknown_product_goes_to_retrieval_not_to_which_account() -> None:
    classification = Classification(
        intent="fees_question",
        route="knowledge",
        search_query="Opłata",
        slots={"fee_topic": "account"},
    )
    text = "Mam 24 lata i Konto Bursztyn, wpływa mi 1 000 zł. Ile płacę za konto i kartę?"
    events, knowledge, model = llm_turn(conversation(), classification, text)
    assert knowledge.queries and model.calls == 1
    assert "którego konta" not in _said(events)


def test_answer_rules_use_the_named_product_and_facts_from_the_question() -> None:
    assert "zamiast dopytywać o produkt" in with_answer_rules("", "text")


# --- B. pytanie o to, co klient sam powiedział ---


def test_age_question_is_answered_from_the_conversation_without_the_ragger() -> None:
    conv = _conversation(
        ("user", "Mam 24 lata i Konto Bursztyn"), ("bot", "Poniżej 26 lat bezpłatne.")
    )
    ragger, _, events = _say(conv, "ile mam lat?", rewriter=FakeRewriter({}))
    assert not ragger.calls
    assert "24 lat" in _said(events)


def test_age_question_never_invents_an_age() -> None:
    conv = _conversation(("user", "cześć"), ("bot", "Dzień dobry."))
    ragger, _, events = _say(conv, "ile mam lat?", rewriter=FakeRewriter({}))
    assert not ragger.calls
    assert not any(ch.isdigit() for ch in _said(events))


# --- C. okres obowiązywania ---


def test_answer_rules_treat_validity_periods_as_current_vs_archive_not_a_contradiction() -> None:
    rules = with_answer_rules("", "text")
    assert "Okres obowiązywania" in rules and "archiwaln" in rules
    assert "nie jest sprzeczność" in rules


# --- D. „a dla innych kot?” po odpowiedzi z dokumentów ---


@pytest.mark.parametrize("text", ["okej, a dla innych kot?", "a dla pozostałych kont?"])
def test_follow_up_about_other_variants_goes_to_knowledge(text: str) -> None:
    conv = _conversation(("user", "ile kosztuje przelew zagraniczny?"), ("bot", LAST_ANSWER))
    conv.turns[-1].knowledge_answer = {"sentences": [LAST_ANSWER]}
    ragger, _, events = _say(conv, text, rewriter=FakeRewriter({}))
    assert ragger.calls
    assert "nie zrozumiał" not in _said(events).casefold()
