"""Magazyn rozmów w pamięci procesu: metadane + burza tur pod eskalację (CORE-09).

Własność konta: CORE-14 (D-83). Trwałość i podgląd admina UI: CORE-12.
"""

import asyncio
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Literal

from bot_core.escalation.store import TranscriptLine

Channel = Literal["text", "voice"]
MAX_CONVERSATIONS = 1000
MAX_TRANSCRIPT_LINES = 200


@dataclass
class Conversation:
    conversation_id: str
    channel: Channel
    persona_id: str
    profile_id: str | None
    owner_account_id: str
    ended: bool = False
    misunderstanding_count: int = 0
    transcript: list[TranscriptLine] = field(default_factory=list)
    # Krótka sekcja krytyczna escalate / mark_ended (REV-01); nie trzymamy przez await knowledge.
    _escalate_lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False, compare=False)

    def mark_ended(self, end: bool) -> None:
        """Monotoniczne zakończenie: nigdy nie obniża `ended` (REV-01)."""
        if end:
            self.ended = True

    def append_turn(self, role: Literal["user", "bot"], text: str) -> None:
        self.transcript.append(TranscriptLine(role=role, text=text))
        overflow = len(self.transcript) - MAX_TRANSCRIPT_LINES
        if overflow > 0:
            del self.transcript[:overflow]


class ConversationStore:
    """Najstarsze rozmowy są usuwane po przekroczeniu limitu, żeby pamięć nie rosła bez końca."""

    def __init__(self, limit: int = MAX_CONVERSATIONS) -> None:
        self._limit = limit
        self._items: OrderedDict[str, Conversation] = OrderedDict()

    def create(
        self,
        channel: Channel,
        persona_id: str,
        profile_id: str | None,
        *,
        owner_account_id: str,
    ) -> Conversation:
        conversation = Conversation(
            uuid.uuid4().hex,
            channel,
            persona_id,
            profile_id,
            owner_account_id=owner_account_id,
        )
        self._items[conversation.conversation_id] = conversation
        while len(self._items) > self._limit:
            self._items.popitem(last=False)
        return conversation

    def get(self, conversation_id: str) -> Conversation | None:
        return self._items.get(conversation_id)

    def get_owned(self, conversation_id: str, owner_account_id: str) -> Conversation | None:
        conversation = self._items.get(conversation_id)
        if conversation is None or conversation.owner_account_id != owner_account_id:
            return None
        return conversation
