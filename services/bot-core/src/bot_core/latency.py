"""Pomiar latencji per etap tury (VA-07); wartości w ms, bez PII w logach."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any

# Klucze z ADR 0001 §5 (bot-core); gateway dodaje stt_ms, tts_ms osobno.
STAGE_KEYS = (
    "classify_ms",
    "rewrite_ms",
    "ragger_ms",
    "ragger_over_budget_ms",
    "llm_ms",
    "turn_total_ms",
)


def _now(loop: asyncio.AbstractEventLoop | None = None) -> float:
    return (loop or asyncio.get_running_loop()).time()


def elapsed_ms(start: float, *, loop: asyncio.AbstractEventLoop | None = None) -> int:
    return max(0, int((_now(loop) - start) * 1000))


_STAGE_FIELD = {
    "classify": "classify_ms",
    "rewrite": "rewrite_ms",
    "ragger": "ragger_ms",
    "answer_llm": "llm_ms",
}


@dataclass
class TurnLatencyMs:
    classify_ms: int | None = None
    # Przepisanie pytania klienta na zapytanie do Raggera (D-110).
    rewrite_ms: int | None = None
    ragger_ms: int | None = None
    # D-103: o ile wiedza przekroczyła miękki budżet (ms); None = w budżecie.
    ragger_over_budget_ms: int | None = None
    llm_ms: int | None = None
    turn_total_ms: int | None = None
    # Metadane od klienta głosu (gateway), np. stt_ms przed dotarciem do bot-core.
    client: dict[str, int] = field(default_factory=dict)
    # Etap w toku (classify|rewrite|ragger|answer_llm): przy timeoucie wiemy, który zjadł limit.
    stage: str | None = None
    stage_started: float | None = None
    # Wynik klasyfikatora zachowany na wypadek timeoutu w dalszych etapach.
    classification: Any = None

    def enter(self, stage: str, *, loop: asyncio.AbstractEventLoop | None = None) -> None:
        self.stage = stage
        self.stage_started = _now(loop)

    def leave(self) -> None:
        """Etap zakończony normalnie (czas zapisał już wywołujący)."""
        self.stage = self.stage_started = None

    def close_stage(self, *, loop: asyncio.AbstractEventLoop | None = None) -> str | None:
        """Zapisuje czas przerwanego etapu; zwraca jego nazwę (None, gdy żaden nie trwał)."""
        stage, started = self.stage, self.stage_started
        self.stage = self.stage_started = None
        if stage is None or started is None:
            return None
        setattr(self, _STAGE_FIELD[stage], elapsed_ms(started, loop=loop))
        return stage

    def merge_client(self, data: dict[str, int] | None) -> None:
        if not data:
            return
        for key, value in data.items():
            if not key.endswith("_ms"):
                continue
            if isinstance(value, int) and value >= 0:
                self.client[key] = value

    def as_dict(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for key in STAGE_KEYS:
            value = getattr(self, key)
            if value is not None:
                out[key] = value
        out.update(self.client)
        return out

    def log_extra(self, conversation_id: str, **metrics: int | None) -> dict[str, Any]:
        payload = {"conversation_id": conversation_id, **self.as_dict(), **metrics}
        return {"latency_ms": payload}
