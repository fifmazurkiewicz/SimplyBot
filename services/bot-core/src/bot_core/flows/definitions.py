"""Rejestr flowów jako dane (D-12). W S1: jeden flow — zastrzeżenie karty."""

from __future__ import annotations

from bot_core.flows.types import FlowDefinition

BLOCK_CARD = FlowDefinition(
    id="block_card",
    intent="card_lost_stolen",
    tool="block_card",
    mode="permanent",
    steps=(
        "list_cards",
        "select_card",
        "prepare",
        "user_confirm",
        "commit",
    ),
)

FLOWS_BY_INTENT: dict[str, FlowDefinition] = {
    BLOCK_CARD.intent: BLOCK_CARD,
}
