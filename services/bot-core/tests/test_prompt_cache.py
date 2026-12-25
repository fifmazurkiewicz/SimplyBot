"""D-144/D-149: stały początek zapytania do modelu, breakpoint cache i liczniki."""

import json
from typing import Any

import httpx
import pytest
from bot_core.debug_trace import TurnDebugCollector
from bot_core.knowledge import Hit, SearchResult
from bot_core.openrouter import OpenRouterClient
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


def _request(hits: list[Hit], query: str, history: str = "") -> dict[str, Any]:
    requests: list[dict[str, Any]] = []
    answerer(OK, requests).answer(SearchResult("ok", hits), query, history=history)
    return requests[0]


def test_system_prefix_is_identical_across_questions_and_documents_and_marked_for_cache() -> None:
    first = _request([TARIFF], "Ile kosztuje przelew SEPA?")
    other = _request([RULES], "Jak zastrzec kartę?", "Klient: Dzień dobry")

    system = first["messages"][0]
    assert system == other["messages"][0]
    assert [part["cache_control"] for part in system["content"]] == [{"type": "ephemeral"}]
    # Ten sam klucz routingu, żeby oba pytania trafiły do tego samego cache u dostawcy.
    assert first["session_id"] == other["session_id"]


def test_everything_variable_comes_after_the_cached_prefix() -> None:
    body = _request([TARIFF], "Pytanie o limit?", "Klient: poprzednia wymiana")
    system, user = body["messages"]

    for variable in (TARIFF.text, "poprzednia wymiana", "Pytanie o limit?"):
        assert variable not in json.dumps(system, ensure_ascii=False)
        assert variable in user["content"]


def test_different_prompt_gets_a_different_cache_route() -> None:
    requests: list[dict[str, Any]] = []
    model = answerer(OK, requests)
    for channel in ("text", "voice"):
        model.answer(SearchResult("ok", HITS), "pytanie", channel=channel)

    assert requests[0]["session_id"] != requests[1]["session_id"]


def test_cache_counters_are_read_from_the_final_stream_chunk() -> None:
    chunks = [
        {"choices": [{"delta": {"content": '{"ok": true}'}, "finish_reason": "stop"}]},
        {
            "choices": [],
            "usage": {
                "cost": 0.001,
                "prompt_tokens": 3504,
                "prompt_tokens_details": {"cached_tokens": 2358, "cache_write_tokens": 2358},
            },
        },
    ]
    stream = "".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n"
    transport = httpx.MockTransport(
        lambda _r: httpx.Response(200, text=stream, headers={"content-type": "text/event-stream"})
    )
    timings: dict[str, dict[str, int | None]] = {}
    token = llm_timings.set(timings)
    try:
        OpenRouterClient("synthetic", transport=transport).complete(
            "pytanie",
            {"type": "object"},
            "instrukcja",
            tool_name="answer_knowledge",
            response_format=True,
            cache_system=True,
        )
    finally:
        llm_timings.reset(token)

    timing = timings["answer_llm_ms"]
    assert (timing["cached_tokens"], timing["cache_write_tokens"]) == (2358, 2358)
