"""D-144: stały początek zapytania do modelu (implicit caching) i liczniki cache."""

import json
from typing import Any

import pytest
from bot_core.debug_trace import TurnDebugCollector
from bot_core.knowledge import Hit, SearchResult
from bot_core.spans import Span, llm_timings, record_llm_timing

from .test_bot_core_answer import answerer

# Kolejność trafności celowo inna niż alfabetyczna po dokumencie.
TARIFF = Hit("b-taryfa", "Taryfa", "Przelew SEPA 5 zł.", "s. 2", 0.9)
RULES = Hit("a-regulamin", "Regulamin", "Zasady przelewów.", "s. 9", 0.8)
HITS = [TARIFF, RULES]
OK = {"sentences": ["Odpowiedź."], "sources": [0]}


def _user_message(query: str, history: str = "") -> str:
    requests: list[dict[str, Any]] = []
    answerer(OK, requests).answer(SearchResult("ok", HITS), query, history=history)
    content: str = requests[0]["messages"][1]["content"]
    return content


def test_follow_up_shares_everything_up_to_the_documents_and_question_is_last() -> None:
    first = _user_message("Ile kosztuje przelew SEPA?")
    follow_up = _user_message("a w oddziale?", "Klient: Ile kosztuje przelew SEPA?")

    shared = first[: first.index('"conversation"')]
    assert "Zasady przelewów." in shared
    assert follow_up.startswith(shared)
    assert list(json.loads(follow_up)) == ["documents", "conversation", "tool_results", "question"]
    assert follow_up.endswith('"question": "a w oddziale?"}')


def test_documents_keep_search_relevance_order() -> None:
    documents = json.loads(_user_message("pytanie"))["documents"]

    assert [(d["source"], d["text"]) for d in documents] == [(0, TARIFF.text), (1, RULES.text)]


def _timing(usage: Any) -> dict[str, int | None]:
    timings: dict[str, dict[str, int | None]] = {}
    token = llm_timings.set(timings)
    try:
        record_llm_timing(None, "rewrite_llm", {"usage": usage}, total_ms=10, ttft_ms=None)
    finally:
        llm_timings.reset(token)
    return timings["rewrite_ms"]


def test_cache_counters_reach_debug_unmasked() -> None:
    timing = _timing(
        {
            "prompt_tokens": 9000,
            "prompt_tokens_details": {"cached_tokens": 8000, "cache_write_tokens": 0},
        }
    )
    collector = TurnDebugCollector(user_text="x", dialog_state={})
    collector.llm["rewrite_ms"] = timing
    collector.set_timing(stages={}, turn_limit_ms=None, timeout_stage=None)

    shown = collector.as_dict()["timing"]["llm"]["rewrite_ms"]

    assert (shown["prompt_tokens"], shown["cached_tokens"], shown["cache_write_tokens"]) == (
        9000,
        8000,
        0,
    )


@pytest.mark.parametrize(
    "usage",
    [None, {}, {"prompt_tokens_details": None}, {"prompt_tokens_details": {"cached_tokens": "1"}}],
)
def test_missing_or_malformed_cache_fields_are_null_not_an_error(usage: Any) -> None:
    timing = _timing(usage)

    assert timing["cached_tokens"] is None
    assert timing["cache_write_tokens"] is None
    assert timing["prompt_tokens"] is None


def test_cache_counters_reach_the_langfuse_span() -> None:
    span = Span("answer_llm")
    usage = {"prompt_tokens": 9000, "prompt_tokens_details": {"cached_tokens": 8000}}

    record_llm_timing(span, "answer_llm", {"usage": usage}, total_ms=10, ttft_ms=None)

    assert (span.metadata["prompt_tokens"], span.metadata["cached_tokens"]) == (9000, 8000)
    assert span.metadata["cache_write_tokens"] is None
