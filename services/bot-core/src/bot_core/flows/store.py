"""Stan flow per rozmowa (w pamięci procesu, jak ConversationStore)."""

from __future__ import annotations

from bot_core.flows.types import FlowState


class FlowStateStore:
    def __init__(self) -> None:
        self._items: dict[str, FlowState] = {}

    def get(self, conversation_id: str) -> FlowState | None:
        return self._items.get(conversation_id)

    def put(self, state: FlowState) -> None:
        self._items[state.conversation_id] = state

    def clear(self, conversation_id: str) -> None:
        self._items.pop(conversation_id, None)
