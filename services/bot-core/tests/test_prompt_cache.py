"""D-144: stały początek zapytania do modelu (implicit caching) i liczniki cache."""

import json
from typing import Any

import pytest
from bot_core.debug_trace import TurnDebugCollector
from bot_core.knowledge import Hit, SearchResult
from bot_core.spans import Span, llm_timings, record_llm_timing

from .test_bot_core_answer import answerer

# Kolejność trafności celowo inna niż kolejność stabilna; dwa fragmenty tej samej strony.
TARIFF = Hit("b-taryfa", "Taryfa", "Przelew SEPA 5 zł.", "s. 2", 0.9, chunk_id="c2")
RULES = Hit("a-regulamin", "Regulamin", "Zasady przelewów.", "s. 9", 0.8, chunk_id="c9")
SAME_PAGE = Hit("b-taryfa", "Taryfa", "Przelew w oddziale 10 zł.", "s. 2", 0.7, chunk_id="c1")
HITS = [TARIFF, RULES, SAME_PAGE]
OK = {"sentences": ["Odpowiedź."], "sources": [0]}


def _user_message(hits: list[Hit], query: str, history: str = "") -> str:
    requests: list[dict[str, Any]] = []
    answerer(OK, requests).answer(SearchResult("ok", hits), query, history=history)
    content: str = requests[0]["messages"][1]["content"]
    return content


def test_follow_up_shares_everything_up_to_the_documents_and_question_is_last() -> None:
    first = _user_message(HITS, "Ile kosztuje przelew SEPA?")
    follow_up = _user_message(HITS, "a w oddziale?", "Klient: Ile kosztuje przelew SEPA?")

    shared = first[: first.index('"conversation"')]
    assert "Przelew w oddziale 10 zł." in shared
    assert follow_up.startswith(shared)
    payload = json.loads(follow_up)
    assert list(payload) == [
        "documents",
        "conversation",
        "tool_results",
        "documents_by_relevance",
        "question",
    ]
    assert follow_up.endswith('"question": "a w oddziale?"}')


def test_same_fragments_in_another_order_give_identical_document_text() -> None:
    first = json.loads(_user_message(HITS, "pytanie"))
    second = json.loads(_user_message(HITS[::-1], "pytanie"))

    assert json.dumps(first["documents"]) == json.dumps(second["documents"])
    assert [d["text"] for d in first["documents"]] == [RULES.text, SAME_PAGE.text, TARIFF.text]
    # Trafność nie ginie: numery `source` w kolejności wyszukiwarki, poza częścią wspólną.
    assert first["documents_by_relevance"] == [2, 0, 1]
    assert second["documents_by_relevance"] == [1, 0, 2]


@pytest.mark.parametrize("hits", [HITS, HITS[::-1]], ids=["ranked", "reversed"])
def test_source_number_cites_the_document_the_model_saw_under_it(hits: list[Hit]) -> None:
    requests: list[dict[str, Any]] = []
    model = answerer({"sentences": ["Odpowiedź."], "sources": [2]}, requests)

    reply = model.answer(SearchResult("ok", hits), "pytanie")

    seen = json.loads(requests[0]["messages"][1]["content"])["documents"][2]
    assert seen["source"] == 2 and seen["text"] == TARIFF.text
    assert reply.citations == [TARIFF]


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
