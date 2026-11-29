"""Magazyn rozmów w pamięci procesu (S0): tylko metadane, bez treści wypowiedzi.

Transkrypty (po redakcji PII), trwałość i własność rozmowy: S2 (CORE-12/14, D-83).
"""

import uuid
from collections import OrderedDict
from dataclasses import dataclass
from typing import Literal

Channel = Literal["text", "voice"]
MAX_CONVERSATIONS = 1000


@dataclass
class Conversation:
    conversation_id: str
    channel: Channel
    persona_id: str | None
    profile_id: str | None
    ended: bool = False


class ConversationStore:
    """Najstarsze rozmowy są usuwane po przekroczeniu limitu, żeby pamięć nie rosła bez końca."""

    def __init__(self, limit: int = MAX_CONVERSATIONS) -> None:
        self._limit = limit
        self._items: OrderedDict[str, Conversation] = OrderedDict()

    def create(
        self, channel: Channel, persona_id: str | None, profile_id: str | None
    ) -> Conversation:
        conversation = Conversation(uuid.uuid4().hex, channel, persona_id, profile_id)
        self._items[conversation.conversation_id] = conversation
        while len(self._items) > self._limit:
            self._items.popitem(last=False)
        return conversation

    def get(self, conversation_id: str) -> Conversation | None:
        return self._items.get(conversation_id)
