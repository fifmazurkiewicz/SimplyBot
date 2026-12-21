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
