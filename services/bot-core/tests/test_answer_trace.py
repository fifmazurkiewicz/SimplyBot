"""Debug: sekcja `answer` — kategoria odmowy i surowy wynik modelu (bez płatnych wywołań)."""

from typing import Any

import httpx
from bot_core.debug_trace import TurnDebugCollector
from bot_core.knowledge import Hit, SearchResult
from bot_core.openrouter import OpenRouterClient

from .test_bot_core_answer import HIT, answerer


def _trace(arguments: dict[str, Any], hits: list[Hit] | None = None) -> dict[str, Any]:
    model = answerer(arguments, [])
    reply = model.answer(SearchResult("ok", hits or [HIT]), "ile kosztuje wypłata?")
    assert reply.answer_trace is not None
    return reply.answer_trace


def test_model_decline_keeps_reason_for_operator_but_not_for_client() -> None:
    reason = "dokumenty dotyczą Konta bez Granic, pytanie o Konto dla Młodych"
    model = answerer({"sentences": [], "sources": [], "reason": reason}, [])
    reply = model.answer(SearchResult("ok", [HIT]), "q")
    trace = reply.answer_trace
    assert trace is not None
    assert trace["abstain_reason"] == "model_declined"
    assert trace["model"]["reason"] == reason
    assert reason not in " ".join(reply.sentences)


def test_ungrounded_number_reports_rejected_sentences() -> None:
    trace = _trace({"sentences": ["Wypłata kosztuje 99 zł."], "sources": [0]})
    assert trace["abstain_reason"] == "guard_rejected"
    assert trace["detail"] == "ungrounded_number"
    assert trace["rejected_sentences"] == ["Wypłata kosztuje 99 zł."]


def test_successful_answer_lists_used_sources() -> None:
    trace = _trace({"sentences": ["Wypłata kosztuje 10 złotych."], "sources": [0]})
    assert trace["abstain_reason"] is None
    assert trace["model"]["sources"] == [{"index": 0, "title": "Taryfa opłat", "locator": "§ 4"}]


def test_clarification_is_categorised() -> None:
    trace = _trace(
        {"sentences": ["Której karty dotyczy pytanie?"], "sources": [], "needs_clarification": True}
    )
    assert trace["abstain_reason"] == "clarify"


def test_no_hits_and_provider_error() -> None:
    model = answerer({"sentences": [], "sources": []}, [])
    no_hits = model.answer(SearchResult("ok", []), "q").answer_trace
    assert no_hits is not None
    assert no_hits["abstain_reason"] == "no_hits"

    def boom(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500)

    failing = type(model)(OpenRouterClient("synthetic", transport=httpx.MockTransport(boom)))
    trace = failing.answer(SearchResult("ok", [HIT]), "q").answer_trace
    assert trace is not None
    assert trace["abstain_reason"] in {"provider_error", "timeout"}


def test_collector_finalizes_timeout_and_masks_secrets() -> None:
    collector = TurnDebugCollector(user_text="q", dialog_state={})
    collector.finalize_answer(
        reason="technical:timeout:answer_llm",
        failure_reason="timeout:answer_llm",
        clarify_reason=None,
    )
    assert collector.answer is not None
    assert collector.answer["abstain_reason"] == "timeout"
    collector.set_answer(
        {"abstain_reason": "model_declined", "model": {"reason": "PESEL 44051401359"}}
    )
    collector.finalize_answer(reason="abstain", failure_reason=None, clarify_reason=None)
    dumped = str(collector.as_dict()["answer"])
    assert "44051401359" not in dumped
    assert collector.as_dict()["answer"]["outcome"] == "abstained"
