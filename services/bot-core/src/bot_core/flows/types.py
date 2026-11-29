"""Typy maszyny stanów: flow jako dane (D-12, CORE-06)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

FlowPhase = Literal[
    "selecting_card",
    "awaiting_confirmation",
    "committing",
    "completed",
    "cancelled",
    "failed",
]


@dataclass(frozen=True)
class FlowDefinition:
    """Deklaracja flow: intencja, narzędzie prepare/commit, tryb."""

    id: str
    intent: str
    tool: str
    mode: str
    # Kroki opisowe (dokumentacja / przyszłe generyczne silniki).
    steps: tuple[str, ...]


@dataclass(frozen=True)
class CardOption:
    card_ref: str
    card_type: str
    last4: str
    status: str


@dataclass
class FlowState:
    flow_id: str
    intent: str
    conversation_id: str
    persona_id: str
    phase: FlowPhase
    cards: list[CardOption] = field(default_factory=list)
    selected_card_ref: str | None = None
    confirmation_id: str | None = None
    confirmation_expires_at: float | None = None
    effect: dict[str, Any] | None = None
    last_result: dict[str, Any] | None = None
    error_code: str | None = None
    clarify_attempts: int = 0


@dataclass(frozen=True)
class FlowReply:
    sentences: tuple[str, ...]
    intent: str
    route: Literal["action"] = "action"
    active: bool = True
    end_conversation: bool = False
