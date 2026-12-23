"""Odmowa tylko bez dokumentów; o trafności rozstrzyga filtr Decisions Raggera (próg 0,55)."""

from typing import Any

import pytest
from bot_core.debug_trace import decision_check
from bot_core.knowledge import Hit, SearchResult
from bot_core.prompts import ANSWER_TEXT, ANSWER_VOICE, with_answer_rules

from tests.test_bot_core_answer import answerer

GUIDE = Hit("g", "Przewodnik", "Przelew zagraniczny zlecisz w aplikacji IKO.", "s. 2", 1)


@pytest.mark.parametrize("prompt", [ANSWER_TEXT, ANSWER_VOICE, "Krótko."])
def test_every_prompt_requires_partial_answer_and_refusal_only_without_topic(prompt: str) -> None:
    system = with_answer_rules(prompt)
    assert "wyraźnie zaznacz, czego w dokumentach brakuje" in system
    assert "tylko wtedy, gdy żaden dokument nie dotyczy pytania" in system
    assert "z dokumentów ogólnych" in system  # reguła o innym produkcie zostaje


def test_partial_answer_that_states_the_gap_reaches_the_customer() -> None:
    sentences = [
        "Przelew zagraniczny zlecisz w aplikacji IKO.",
        "W dokumentach brakuje informacji o opłacie.",
    ]
    requests: list[dict[str, Any]] = []
    reply = answerer({"sentences": sentences, "sources": [0]}, requests).answer(
        SearchResult("ok", [GUIDE]), "Ile kosztuje przelew zagraniczny?"
    )
    assert reply.sentences[:2] == sentences
    assert reply.citations == [GUIDE]
    assert len(requests) == 1


def test_no_documents_refuses_without_calling_the_model() -> None:
    requests: list[dict[str, Any]] = []
    reply = answerer({}, requests).answer(SearchResult("no_evidence"), "Ile kosztuje przelew?")
    assert requests == []
    assert reply.citations == []


SCORED = {"stages": {"gemini_decisions": {"p_yes": 0.6}}}
UNSCORED = {"stages": {"gemini_decisions": None}}


@pytest.mark.parametrize(
    "degraded,results,status,unverified",
    [
        ([], [SCORED, SCORED], "verified", 0),
        (["gemini_decisions_skipped"], [UNSCORED, UNSCORED], "skipped", 2),
        ([], [SCORED, UNSCORED], "unverified", 1),
        ([], [], "no_documents", 0),
    ],
)
def test_debug_says_whether_decisions_verified_the_documents(
    degraded: list[str], results: list[dict[str, Any]], status: str, unverified: int
) -> None:
    check = decision_check({"degraded": degraded, "results": results})
    assert check == {
        "threshold_sent": 0.55,
        "status": status,
        "documents_passed": len(results),
        "documents_unverified": unverified,
    }


@pytest.mark.parametrize("prompt", [ANSWER_TEXT, ANSWER_VOICE, "Krótko."])
def test_general_rule_question_is_answered_per_document_not_clarified(prompt: str) -> None:
    """golden20 (a): „z jakim wyprzedzeniem bank informuje o zmianie regulaminu” nie dopytuje."""
    system = with_answer_rules(prompt)
    assert "Nie dopytuj wtedy „który regulamin”" in system
    # Dopytanie o wariant przy kwotach, opłatach i limitach zostaje.
    assert "nie pyta o kwotę, opłatę ani limit" in system
