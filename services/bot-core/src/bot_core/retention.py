"""Retencja rozmów / nagrań / eskalacji (OPS-02, D-108).

`days <= 0` wyłącza dany TTL (zostaje limit FIFO magazynu).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from bot_core.config import Settings
    from bot_core.conversations import ConversationStore
    from bot_core.escalation.store import EscalationStore
    from bot_core.flows.store import FlowStateStore


def parse_created_at(value: str) -> datetime:
    """ISO-8601 z `Conversation.created_at` / eskalacji → aware UTC."""
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    parsed = datetime.fromisoformat(raw)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def is_older_than(created_at: str, *, days: int, now: datetime | None = None) -> bool:
    """True gdy rekord przekroczył okres retencji."""
    if days <= 0:
        return False
    clock = now if now is not None else datetime.now(UTC)
    return parse_created_at(created_at) + timedelta(days=days) <= clock


def apply_retention(
    store: ConversationStore,
    escalations: EscalationStore,
    settings: Settings,
    *,
    now: datetime | None = None,
    flow_store: FlowStateStore | None = None,
) -> dict[str, Any]:
    """Purge wygasłych rozmów/nagrań/eskalacji wg D-108."""
    clock = now if now is not None else datetime.now(UTC)
    conv_stats = store.purge_expired(
        transcript_days=settings.conversation_retention_days,
        recording_days=settings.retention_recording_days,
        now=clock,
    )
    removed_ids: list[str] = list(conv_stats.get("removed_ids") or [])
    if flow_store is not None:
        for cid in removed_ids:
            flow_store.clear(cid)
    esc_removed = escalations.purge_expired(days=settings.retention_transcript_days, now=clock)
    for cid in list(escalations.conversation_ids()):
        if store.get(cid) is None:
            esc_removed += escalations.delete_for_conversation(cid)
    return {
        "conversations_removed": conv_stats["conversations_removed"],
        "recordings_cleared": conv_stats["recordings_cleared"],
        "escalations_removed": esc_removed,
        "removed_ids": removed_ids,
    }
