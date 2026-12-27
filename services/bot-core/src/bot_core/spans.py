"""Spany bieżącej tury. Bez zależności od reszty bot-core, żeby klienci LLM mogli ich używać."""

import secrets
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any


@dataclass
class Span:
    name: str
    kind: str = "span"  # span | generation
    parent_id: str = ""
    span_id: str = field(default_factory=lambda: secrets.token_hex(8))
    start_ns: int = field(default_factory=time.time_ns)
    end_ns: int = 0
    input: Any = None
    output: Any = None
    metadata: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    model: str | None = None
    usage: dict[str, int] | None = None
    cost_usd: Decimal | None = None


@dataclass
class TurnRecord:
    conversation: Any
    text: str
    trace_id: str
    request_id: str
    root: Span
    spans: list[Span] = field(default_factory=list)


current_turn: ContextVar[TurnRecord | None] = ContextVar("bot_core_turn_record", default=None)
parent_span: ContextVar[str | None] = ContextVar("bot_coreparent_span_span", default=None)


# Czasy wywołań LLM bieżącej tury (Debug), klucz = etap w `timing.stages`; także bez Langfuse.
llm_timings: ContextVar[dict[str, dict[str, int | None]] | None] = ContextVar(
    "bot_core_llm_timings", default=None
)

# `perf_counter` startu bieżącej tury: punkt zerowy dla `llm_request_ms`.
turn_started_at: ContextVar[float | None] = ContextVar("bot_core_turn_started_at", default=None)

_TIMING_STAGE = {
    "classify_llm": "classify_ms",
    "classify_decision": "classify_ms",
    "rewrite_llm": "rewrite_ms",
    "answer_llm": "answer_llm_ms",
}


def _count(source: Any, key: str) -> int | None:
    value = source.get(key) if isinstance(source, dict) else None
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def record_llm_timing(
    span: Span | None,
    name: str,
    data: Any,
    *,
    total_ms: int,
    ttft_ms: int | None,
    sent_at: float | None = None,
    extra: dict[str, int] | None = None,
) -> None:
    """TTFT (pierwszy token; None bez streamingu), czas, tokeny wejścia/cache/wyjścia, tokeny/s."""
    usage = data.get("usage") if isinstance(data, dict) else None
    details = usage.get("prompt_tokens_details") if isinstance(usage, dict) else None
    tokens = _count(usage, "completion_tokens")
    # D-160: tylko model odpowiedzi; `llm_request_ms + ttft_ms` = pierwszy token w turze.
    turn_start = turn_started_at.get()
    request = (
        {"llm_request_ms": max(0, int((sent_at - turn_start) * 1000))}
        if name == "answer_llm" and sent_at is not None and turn_start is not None
        else {}
    )
    timing = {
        **request,
        "total_ms": total_ms,
        "ttft_ms": ttft_ms,
        # D-144: brak pola u dostawcy → null (to nie to samo co 0 trafień w cache).
        "prompt_tokens": _count(usage, "prompt_tokens"),
        "cached_tokens": _count(details, "cached_tokens"),
        "cache_write_tokens": _count(details, "cache_write_tokens"),
        "output_tokens": tokens,
        "tokens_per_s": round(tokens * 1000 / total_ms) if tokens and total_ms > 0 else None,
        # Streaming zdań: czas do pierwszego ukończonego zdania (brak = nie streamowano).
        **(extra or {}),
    }
    if span is not None:
        span.metadata.update(timing)
    timings = llm_timings.get()
    if timings is not None and (stage := _TIMING_STAGE.get(name)):
        timings[stage] = timing


def ttft_metrics() -> dict[str, int | None]:
    """Płaskie metryki TTFT bieżącej tury (D-162); None = brak wywołania, streamingu lub błąd."""
    timings = llm_timings.get() or {}
    answer = timings.get("answer_llm_ms", {})
    sent, ttft = answer.get("llm_request_ms"), answer.get("ttft_ms")
    return {
        # Od początku tury; TTFT przepisania liczony od wysłania jego zapytania.
        "answer_ttft_ms": sent + ttft if sent is not None and ttft is not None else None,
        "rewrite_ttft_ms": timings.get("rewrite_ms", {}).get("ttft_ms"),
    }


@contextmanager
def observation(
    name: str, *, generation: bool = False, input: Any = None, **metadata: Any
) -> Iterator[Span | None]:
    """Span w bieżącej turze (zagnieżdża się); poza turą lub bez Langfuse nic nie robi."""
    record = current_turn.get()
    if record is None:
        yield None
        return
    span = Span(
        name=name,
        kind="generation" if generation else "span",
        parent_id=parent_span.get() or record.root.span_id,
        input=input,
        metadata=dict(metadata),
    )
    record.spans.append(span)  # od razu: span przerwanej lub spóźnionej pracy też wychodzi
    token = parent_span.set(span.span_id)
    try:
        yield span
    except BaseException as error:
        span.error = type(error).__name__  # tylko nazwa klasy: komunikat może nieść sekret
        raise
    finally:
        parent_span.reset(token)
        span.end_ns = time.time_ns()


def record_llm_result(span: Span | None, data: Any, cost: Decimal | None) -> None:
    """Model, tokeny, koszt i surowa odpowiedź dostawcy (format OpenRouter)."""
    if span is None or not isinstance(data, dict):
        return
    usage = data.get("usage")
    if isinstance(usage, dict):
        span.usage = {
            name: value
            for name, key in (
                ("input", "prompt_tokens"),
                ("output", "completion_tokens"),
                ("total", "total_tokens"),
            )
            if isinstance(value := usage.get(key), int)
        }
    if isinstance(data.get("model"), str):
        span.model = data["model"]
    span.cost_usd = cost
    span.output = data.get("choices") or data.get("answers")
