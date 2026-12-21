"""Magazyn rozmów w pamięci procesu: metadane + burza tur pod eskalację (CORE-09).

Własność konta: CORE-14 (D-83). Podgląd admina API: CORE-12.
Retencja czasowa: OPS-02 / D-108 (`bot_core.retention`).
"""

import asyncio
import base64
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

from bot_core.escalation.store import TranscriptLine
from bot_core.knowledge import Hit
from bot_core.retention import is_older_than

Channel = Literal["text", "voice"]
MAX_CONVERSATIONS = 1000
MAX_TRANSCRIPT_LINES = 200
SUMMARY_MAX_CHARS = 120


@dataclass(frozen=True)
class CitationRef:
    doc_id: str
    title: str
    locator: str
    # Pola strukturalne cytatu (RG-CITATION-SCHEMA); None dla źródeł bez nich.
    chunk_id: str | None = None
    page: int | None = None
    page_end: int | None = None
    section: str | None = None
    content_hash: str | None = None
    url: str | None = None

    @classmethod
    def from_hit(cls, hit: Hit) -> "CitationRef":
        return cls(
            hit.doc_id,
            hit.title,
            hit.locator,
            hit.chunk_id,
            hit.page,
            hit.page_end,
            hit.section,
            hit.content_hash,
            hit.url,
        )


def citation_payload(c: "CitationRef | Hit") -> dict[str, Any]:
    """JSON cytatu: stare klucze zawsze; pola strukturalne tylko, gdy znane (zgodność wstecz)."""
    out: dict[str, Any] = {"doc_id": c.doc_id, "title": c.title, "locator": c.locator}
    for name in ("chunk_id", "page", "page_end", "section", "content_hash", "url"):
        value = getattr(c, name, None)
        if value is not None:
            out[name] = value
    return out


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
    voice_fee_correction: str | None = None
    pending_clarification: PendingClarification | None = None
    # D-109: rozmowa Gemini Live (przeglądarka ↔ Gemini, wiedza przez narzędzie bot-core).
    live: bool = False
    # Tryb rozmowy głosowej dla TEJ rozmowy (chained_elevenlabs | gemini_live); tekst = None.
    voice_mode: str | None = None
    # Ostatni faktycznie wyemitowany filler; stan per rozmowa zapobiega powtórzeniu z rzędu.
    last_voice_filler: str | None = None
    live_asks: int = 0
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
            "voice_mode": conversation.voice_mode,
            "created_at": conversation.created_at,
            "escalated": escalated,
            "summary": conversation.summary(),
            "owner_account_id": conversation.owner_account_id,
        }

    def delete(self, conversation_id: str) -> Conversation | None:
        """Usuwa rozmowę (nagranie i Debug giną razem z obiektem)."""
        return self._items.pop(conversation_id, None)

    def delete_for_owner(self, owner_account_id: str) -> list[str]:
        """Usuwa wszystkie rozmowy konta; zwraca usunięte id."""
        ids = [
            cid
            for cid, item in list(self._items.items())
            if item.owner_account_id == owner_account_id
        ]
        for cid in ids:
            self._items.pop(cid, None)
        return ids

    def list_for_owner(self, owner_account_id: str) -> list[Conversation]:
        return [
            item
            for item in reversed(self._items.values())
            if item.owner_account_id == owner_account_id
        ]

    def purge_expired(
        self,
        *,
        transcript_days: int,
        recording_days: int,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        """Kasuje wygasłe rozmowy; z żywych zdejmuje tylko wygasłe nagrania."""
        clock = now if now is not None else datetime.now(UTC)
        removed_ids: list[str] = []
        recordings_cleared = 0
        for cid, item in list(self._items.items()):
            if is_older_than(item.created_at, days=transcript_days, now=clock):
                self._items.pop(cid, None)
                removed_ids.append(cid)
                continue
            if item.recording is not None and is_older_than(
                item.created_at, days=recording_days, now=clock
            ):
                item.recording = None
                item.recording_media_type = "application/octet-stream"
                recordings_cleared += 1
        return {
            "conversations_removed": len(removed_ids),
            "recordings_cleared": recordings_cleared,
            "removed_ids": removed_ids,
        }

    def export_for_owner(self, owner_account_id: str) -> dict[str, Any]:
        """Eksport RODO: wyłącznie rozmowy wskazanego konta (bez cudzych)."""
        conversations: list[dict[str, Any]] = []
        for item in self.list_for_owner(owner_account_id):
            turns: list[dict[str, Any]] = []
            for turn in item.turns:
                row: dict[str, Any] = {
                    "role": turn.role,
                    "text": turn.text,
                    "intent": turn.intent,
                    "citations": [citation_payload(c) for c in turn.citations],
                }
                if turn.debug_trace is not None:
                    row["debug_trace"] = turn.debug_trace
                if turn.latency_ms:
                    row["latency_ms"] = turn.latency_ms
                turns.append(row)
            payload: dict[str, Any] = {
                "conversation_id": item.conversation_id,
                "channel": item.channel,
                "created_at": item.created_at,
                "ended": item.ended,
                "persona_id": item.persona_id,
                "profile_id": item.profile_id,
                "product_id": item.product_id,
                # gemini_live: dźwięk szedł wprost do Google (ops-rodo-retention).
                "voice_mode": item.voice_mode,
                "turns": turns,
                "transcript": [{"role": line.role, "text": line.text} for line in item.transcript],
                "has_recording": item.recording is not None,
            }
            if item.recording is not None:
                payload["recording_media_type"] = item.recording_media_type
                payload["recording_base64"] = base64.b64encode(item.recording).decode("ascii")
            conversations.append(payload)
        return {
            "owner_account_id": owner_account_id,
            "exported_at": datetime.now(UTC).isoformat(),
            "conversations": conversations,
        }
