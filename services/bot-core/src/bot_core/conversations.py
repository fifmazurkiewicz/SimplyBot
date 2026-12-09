"""Magazyn rozmów w pamięci procesu: metadane + burza tur pod eskalację (CORE-09).

Własność konta: CORE-14 (D-83). Podgląd admina API: CORE-12.
"""

import asyncio
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

from bot_core.escalation.store import TranscriptLine

Channel = Literal["text", "voice"]
MAX_CONVERSATIONS = 1000
MAX_TRANSCRIPT_LINES = 200
SUMMARY_MAX_CHARS = 120


@dataclass(frozen=True)
class CitationRef:
    doc_id: str
    title: str
    locator: str


@dataclass(frozen=True)
class PendingClarification:
    """Pytanie klienta, na które bot dopytał; następna krótka odpowiedź je uzupełnia."""

    question: str
    bot_text: str
    # Klasyfikacja pierwotnego pytania: gdy LLM nie rozpozna samej odpowiedzi, jedziemy na niej.
    classification: Any = None


@dataclass
class StoredTurn:
    """Tura pod podgląd admina (CORE-12); osobno od płaskiego transcriptu eskalacji."""

    role: Literal["user", "bot"]
    text: str
    intent: str | None = None
    citations: tuple[CitationRef, ...] = ()
    ragger_response: dict[str, Any] | None = None
    knowledge_answer: dict[str, Any] | None = None
    latency_ms: dict[str, int] | None = None
    # D-105: ślad tury dla zakładki Debug (tylko bot; retencja = rozmowa).
    debug_trace: dict[str, Any] | None = None


@dataclass
class Conversation:
    conversation_id: str
    channel: Channel
    persona_id: str
    profile_id: str | None
    owner_account_id: str
    ended: bool = False
    misunderstanding_count: int = 0
    # Produkt z docs/products-catalog.md ustalony w rozmowie (TTL = życie sesji).
    product_id: str | None = None
    # D-106: skąd produkt sesji (jawna wypowiedź, numer tury) i co klient wymienił niejednoznacznie.
    product_source: dict[str, object] | None = None
    mentioned_products: list[str] = field(default_factory=list)
    # Oczekujące dopytanie (slot do uzupełnienia); zużywane przez następną turę.
    pending_clarification: PendingClarification | None = None
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    transcript: list[TranscriptLine] = field(default_factory=list)
    turns: list[StoredTurn] = field(default_factory=list)
    recording: bytes | None = None
    recording_media_type: str = "application/octet-stream"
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

    def add_stored_turn(
        self,
        role: Literal["user", "bot"],
        text: str,
        *,
        intent: str | None = None,
        citations: tuple[CitationRef, ...] = (),
        ragger_response: dict[str, Any] | None = None,
        knowledge_answer: dict[str, Any] | None = None,
        latency_ms: dict[str, int] | None = None,
        debug_trace: dict[str, Any] | None = None,
    ) -> None:
        self.turns.append(
            StoredTurn(
                role=role,
                text=text,
                intent=intent,
                citations=citations,
                ragger_response=ragger_response,
                knowledge_answer=knowledge_answer,
                latency_ms=latency_ms,
                debug_trace=debug_trace,
            )
        )

    def set_recording(self, data: bytes, media_type: str) -> None:
        self.recording = data
        self.recording_media_type = media_type or "application/octet-stream"

    def summary(self) -> str:
        for turn in self.turns:
            if turn.role == "user" and turn.text.strip():
                text = turn.text.strip()
                if len(text) <= SUMMARY_MAX_CHARS:
                    return text
                return text[: SUMMARY_MAX_CHARS - 1] + "…"
        return ""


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

    def list_newest(self, *, channel: Channel | None = None) -> list[Conversation]:
        """Od najnowszej (kolejność wstawienia: ostatnia na końcu OrderedDict)."""
        items = list(reversed(self._items.values()))
        if channel is None:
            return items
        return [item for item in items if item.channel == channel]

    def as_list_item(self, conversation: Conversation, *, escalated: bool) -> dict[str, Any]:
        return {
            "conversation_id": conversation.conversation_id,
            "channel": conversation.channel,
            "created_at": conversation.created_at,
            "escalated": escalated,
            "summary": conversation.summary(),
        }
