"""Magazyn zgłoszeń eskalacji w pamięci procesu (podgląd CORE-12 później)."""

from __future__ import annotations

import uuid
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

Role = Literal["user", "bot"]
MAX_ESCALATIONS = 1000


@dataclass(frozen=True)
class TranscriptLine:
    role: Role
    text: str


@dataclass
class EscalationRecord:
    escalation_id: str
    conversation_id: str
    reason: str
    summary: str
    transcript: list[TranscriptLine]
    channel: str
    persona_id: str
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    def as_dict(self) -> dict[str, Any]:
        return {
            "escalation_id": self.escalation_id,
            "conversation_id": self.conversation_id,
            "reason": self.reason,
            "summary": self.summary,
            "transcript": [{"role": line.role, "text": line.text} for line in self.transcript],
            "channel": self.channel,
            "persona_id": self.persona_id,
            "created_at": self.created_at,
        }


class EscalationStore:
    """Najstarsze zgłoszenia usuwane po limicie (jak ConversationStore)."""

    def __init__(self, limit: int = MAX_ESCALATIONS) -> None:
        self._limit = limit
        self._items: OrderedDict[str, EscalationRecord] = OrderedDict()

    def add(self, record: EscalationRecord) -> EscalationRecord:
        self._items[record.escalation_id] = record
        while len(self._items) > self._limit:
            self._items.popitem(last=False)
        return record

    def all(self) -> list[EscalationRecord]:
        return list(reversed(self._items.values()))

    def for_conversation(self, conversation_id: str) -> EscalationRecord | None:
        for record in reversed(self._items.values()):
            if record.conversation_id == conversation_id:
                return record
        return None

    def conversation_ids(self) -> set[str]:
        return {record.conversation_id for record in self._items.values()}

    def create(
        self,
        *,
        conversation_id: str,
        reason: str,
        summary: str,
        transcript: list[TranscriptLine],
        channel: str,
        persona_id: str,
    ) -> EscalationRecord:
        record = EscalationRecord(
            escalation_id=uuid.uuid4().hex,
            conversation_id=conversation_id,
            reason=reason,
            summary=summary,
            transcript=list(transcript),
            channel=channel,
            persona_id=persona_id,
        )
        return self.add(record)
