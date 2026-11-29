"""Stan flow per rozmowa (w pamięci procesu, jak ConversationStore)."""

from __future__ import annotations

import time
from collections.abc import Callable

from bot_core.flows.types import FlowState

_Clock = Callable[[], float]

# Domyślnie dłużej niż TTL potwierdzenia banku (300 s), by nie kasować awaiting_confirmation.
_DEFAULT_TTL_S = 1800.0


class FlowStateStore:
    def __init__(
        self,
        *,
        ttl_s: float = _DEFAULT_TTL_S,
        clock: _Clock | None = None,
    ) -> None:
        self._items: dict[str, FlowState] = {}
        self._touched_at: dict[str, float] = {}
        self._ttl_s = ttl_s
        self._clock = clock or time.monotonic

    def get(self, conversation_id: str) -> FlowState | None:
        self._expire()
        return self._items.get(conversation_id)

    def put(self, state: FlowState) -> None:
        self._expire()
        self._items[state.conversation_id] = state
        self._touched_at[state.conversation_id] = self._clock()

    def clear(self, conversation_id: str) -> None:
        self._items.pop(conversation_id, None)
        self._touched_at.pop(conversation_id, None)

    def _expire(self) -> None:
        now = self._clock()
        stale = [cid for cid, touched in self._touched_at.items() if now - touched > self._ttl_s]
        for cid in stale:
            self._items.pop(cid, None)
            self._touched_at.pop(cid, None)
