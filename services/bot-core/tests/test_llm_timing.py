"""TTFT i czasy wywołań LLM: parsowanie SSE OpenRoutera, brak TTFT = null, czasy TTS w Debug."""

import json
from typing import Any

import httpx
import pytest
from bot_core.debug_trace import TurnDebugCollector, mask_secrets
from bot_core.decisions import DecisionsClient
from bot_core.openrouter import OpenRouterClient, OpenRouterError, ProcessSpendBudget
from bot_core.spans import llm_timings

SCHEMA = {"type": "object"}


def sse(*chunks: Any, done: bool = True) -> str:
    lines = [": OPENROUTER PROCESSING", ""]
    for chunk in chunks:
        lines += [f"data: {json.dumps(chunk)}", ""]
    if done:
        lines.append("data: [DONE]")
    return "\n".join(lines) + "\n"


def delta(finish: str | None = None, **call: Any) -> dict[str, Any]:
    tool_calls = [{"index": 0, **call}] if call else []
    return {"choices": [{"delta": {"tool_calls": tool_calls}, "finish_reason": finish}]}


ANSWER = (
    delta(type="function", function={"name": "answer_knowledge", "arguments": '{"a":'}),
    delta(function={"arguments": "1}"}),
    delta(finish="tool_calls"),
    {"choices": [], "usage": {"cost": 0.001, "completion_tokens": 180}},
)


def client(body: str, budget: ProcessSpendBudget | None = None) -> OpenRouterClient:
    def handle(request: httpx.Request) -> httpx.Response:
        assert json.loads(request.content)["stream"] is True
        return httpx.Response(200, text=body, headers={"content-type": "text/event-stream"})

    return OpenRouterClient("synthetic", transport=httpx.MockTransport(handle), budget=budget)


def complete(api: OpenRouterClient, timings: dict[str, Any]) -> Any:
    token = llm_timings.set(timings)
    try:
        return api.complete("pytanie", SCHEMA, "prompt", tool_name="answer_knowledge")
    finally:
        llm_timings.reset(token)


def test_stream_is_assembled_and_timed() -> None:
    timings: dict[str, Any] = {}
    result = complete(client(sse(*ANSWER)), timings)
    assert result.arguments == {"a": 1}
    assert str(result.cost_usd) == "0.001"
    timing = timings["answer_llm_ms"]
    assert timing["output_tokens"] == 180
    assert 0 <= timing["ttft_ms"] <= timing["total_ms"]


def test_non_stream_response_has_null_ttft() -> None:
    call = {"type": "function", "function": {"name": "answer_knowledge", "arguments": "{}"}}
    body = {
        "choices": [{"finish_reason": "tool_calls", "message": {"tool_calls": [call]}}],
        "usage": {"cost": 0},
    }
    api = OpenRouterClient(
        "synthetic", transport=httpx.MockTransport(lambda _r: httpx.Response(200, json=body))
    )
    timings: dict[str, Any] = {}
    assert complete(api, timings).arguments == {}
    assert timings["answer_llm_ms"]["ttft_ms"] is None
    assert timings["answer_llm_ms"]["output_tokens"] is None
    assert timings["answer_llm_ms"]["tokens_per_s"] is None


@pytest.mark.parametrize(
    "body",
    [
        sse(*ANSWER, done=False),
        sse(ANSWER[0], {"error": {"code": 502, "message": "secret provider text"}}),
        "data: not-json\n\ndata: [DONE]\n",
        "data: [1]\n\ndata: [DONE]\n",
    ],
    ids=["truncated", "mid-stream-error", "bad-json", "bad-shape"],
)
def test_broken_stream_fails_closed_and_releases_budget(body: str) -> None:
    from decimal import Decimal

    budget = ProcessSpendBudget(Decimal("1"))
    timings: dict[str, Any] = {}
    with pytest.raises(OpenRouterError) as error:
        complete(client(body, budget), timings)
    assert "secret" not in str(error.value)
    assert budget._held == 0 and budget._spent == 0
    assert timings == {}


def test_decisions_call_is_timed_without_ttft() -> None:
    body = {
        "answers": {"intent": {"type": "choice", "choice": "fees", "confidence": 0.9}},
        "usage": {"cost": 0, "completion_tokens": 0},
    }
    decider = DecisionsClient(
        "synthetic",
        {"fees": "opłaty"},
        transport=httpx.MockTransport(lambda _r: httpx.Response(200, json=body)),
    )
    timings: dict[str, Any] = {}
    token = llm_timings.set(timings)
    try:
        decider.decide("ile kosztuje karta")
    finally:
        llm_timings.reset(token)
    assert timings["classify_ms"]["ttft_ms"] is None
    assert timings["classify_ms"]["total_ms"] >= 0


def test_debug_trace_keeps_token_counters_but_still_masks_secrets() -> None:
    collector = TurnDebugCollector(user_text="x", dialog_state={})
    collector.llm["answer_llm_ms"] = {"output_tokens": 180, "tokens_per_s": 69}
    collector.set_timing(stages={}, turn_limit_ms=None, timeout_stage=None)
    assert collector.as_dict()["timing"]["llm"]["answer_llm_ms"] == {
        "output_tokens": 180,
        "tokens_per_s": 69,
    }
    assert mask_secrets({"output_tokens": "sk-1", "access_token": 5}) == {
        "output_tokens": "***",
        "access_token": "***",
    }
