"""FlowStateStore: monotonic + wygaszanie wpisów (CORE-06 IND-REV-08)."""

from __future__ import annotations

from bot_core.flows.store import FlowStateStore
from bot_core.flows.types import FlowState


def test_flow_state_store_expires_stale_entries_with_monotonic_clock() -> None:
    now = {"t": 1000.0}

    def clock() -> float:
        return now["t"]

    store = FlowStateStore(ttl_s=10.0, clock=clock)
    state = FlowState(
        flow_id="block_card",
        intent="card_lost_stolen",
        conversation_id="conv-ttl",
        persona_id="pers_marek",
        phase="awaiting_confirmation",
    )
    store.put(state)
    assert store.get("conv-ttl") is not None

    now["t"] = 1011.0
    assert store.get("conv-ttl") is None
