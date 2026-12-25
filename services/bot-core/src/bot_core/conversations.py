"""Trwały magazyn rozmów SQLite: metadane + tury pod eskalację (CORE-09, D-123).

Własność konta: CORE-14 (D-83). Podgląd admina API: CORE-12.
Retencja czasowa: OPS-02 / D-108 (`bot_core.retention`).
"""

import asyncio
import base64
import json
import sqlite3
import threading
import uuid
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, is_dataclass
from datetime import UTC, datetime
from decimal import Decimal
from functools import partial
from pathlib import Path
from typing import Any, Literal, cast

from bot_core.classifier import Classification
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
    _on_change: Callable[[], None] | None = field(default=None, repr=False, compare=False)

    def __setattr__(self, name: str, value: Any) -> None:
        object.__setattr__(self, name, value)
        callback = getattr(self, "_on_change", None)
        if callback is not None and not name.startswith("_"):
            callback()


@dataclass
class Conversation:
    conversation_id: str
    channel: Channel
    persona_id: str
    profile_id: str | None
    owner_account_id: str
    # D-125: grupa dokumentów, w której szuka ta rozmowa (zmienialna; dostęp sprawdzany co turę).
    doc_group: str = "simplybot"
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
    # D-147: pytanie, które bot zaproponował w ostatniej odpowiedzi; ważne tylko w następnej turze.
    pending_offer: str | None = None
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
    _on_change: Callable[[], None] | None = field(default=None, repr=False, compare=False)

    def __setattr__(self, name: str, value: Any) -> None:
        object.__setattr__(self, name, value)
        callback = getattr(self, "_on_change", None)
        if callback is not None and not name.startswith("_"):
            callback()

    def attach_persistence(self, callback: Callable[[], None]) -> None:
        """Podłącza atomowy zapis obiektu i jego tur po utworzeniu/odczycie."""
        object.__setattr__(self, "_on_change", callback)
        for turn in self.turns:
            object.__setattr__(turn, "_on_change", callback)

    def detach_persistence(self) -> None:
        """Odłącza zapis przed delete/FIFO, żeby stara referencja nie wskrzesiła rekordu."""
        object.__setattr__(self, "_on_change", None)
        for turn in self.turns:
            object.__setattr__(turn, "_on_change", None)

    def mark_ended(self, end: bool) -> None:
        """Monotoniczne zakończenie: nigdy nie obniża `ended` (REV-01)."""
        if end:
            self.ended = True

    def append_turn(self, role: Literal["user", "bot"], text: str) -> None:
        self.transcript.append(TranscriptLine(role=role, text=text))
        overflow = len(self.transcript) - MAX_TRANSCRIPT_LINES
        if overflow > 0:
            del self.transcript[:overflow]
        if self._on_change is not None:
            self._on_change()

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
        turn = StoredTurn(
            role=role,
            text=text,
            intent=intent,
            citations=citations,
            ragger_response=ragger_response,
            knowledge_answer=knowledge_answer,
            latency_ms=latency_ms,
            debug_trace=debug_trace,
        )
        object.__setattr__(turn, "_on_change", self._on_change)
        self.turns.append(turn)
        if self._on_change is not None:
            self._on_change()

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
    """SQLite + cache obiektów; zachowuje dotychczasowy synchroniczny interfejs."""

    def __init__(self, db_path: str = ":memory:", limit: int = MAX_CONVERSATIONS) -> None:
        self._limit = limit
        self._items: OrderedDict[str, Conversation] = OrderedDict()
        self._lock = threading.RLock()
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(db_path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA foreign_keys = ON")
        self._db.execute("PRAGMA journal_mode = WAL")
        self._db.execute(
            """
            CREATE TABLE IF NOT EXISTS conversations (
                conversation_id TEXT PRIMARY KEY,
                channel TEXT NOT NULL CHECK (channel IN ('text', 'voice')),
                owner_account_id TEXT NOT NULL,
                created_at TEXT NOT NULL,
                state_json TEXT NOT NULL,
                recording BLOB,
                recording_media_type TEXT NOT NULL
            )
            """
        )
        self._db.execute(
            "CREATE INDEX IF NOT EXISTS idx_conversations_created_at ON conversations(created_at)"
        )
        self._db.execute(
            "CREATE INDEX IF NOT EXISTS idx_conversations_owner "
            "ON conversations(owner_account_id, created_at)"
        )
        self._db.commit()
        self._load()

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def _load(self) -> None:
        rows = self._db.execute(
            "SELECT * FROM conversations ORDER BY created_at ASC, rowid ASC"
        ).fetchall()
        for row in rows:
            conversation = _conversation_from_row(row)
            conversation.attach_persistence(partial(self._save, conversation))
            self._items[conversation.conversation_id] = conversation

    def _save(self, conversation: Conversation) -> None:
        with self._lock:
            # Delete, retencja lub FIFO mogły odłączyć obiekt podczas trwającej tury.
            if self._items.get(conversation.conversation_id) is not conversation:
                return
            state = json.dumps(
                _conversation_state(conversation),
                ensure_ascii=False,
                separators=(",", ":"),
                default=_json_default,
            )
            with self._db:
                self._db.execute(
                    """
                    INSERT INTO conversations (
                        conversation_id, channel, owner_account_id, created_at, state_json,
                        recording, recording_media_type
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(conversation_id) DO UPDATE SET
                        channel=excluded.channel,
                        owner_account_id=excluded.owner_account_id,
                        created_at=excluded.created_at,
                        state_json=excluded.state_json,
                        recording=excluded.recording,
                        recording_media_type=excluded.recording_media_type
                    """,
                    (
                        conversation.conversation_id,
                        conversation.channel,
                        conversation.owner_account_id,
                        conversation.created_at,
                        state,
                        conversation.recording,
                        conversation.recording_media_type,
                    ),
                )

    def create(
        self,
        channel: Channel,
        persona_id: str,
        profile_id: str | None,
        *,
        owner_account_id: str,
        doc_group: str = "simplybot",
    ) -> Conversation:
        conversation = Conversation(
            uuid.uuid4().hex,
            channel,
            persona_id,
            profile_id,
            owner_account_id=owner_account_id,
            doc_group=doc_group,
        )
        self._items[conversation.conversation_id] = conversation
        conversation.attach_persistence(lambda: self._save(conversation))
        self._save(conversation)
        while len(self._items) > self._limit:
            oldest_id, oldest = self._items.popitem(last=False)
            oldest.detach_persistence()
            with self._lock, self._db:
                self._db.execute(
                    "DELETE FROM conversations WHERE conversation_id = ?", (oldest_id,)
                )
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
            "doc_group": conversation.doc_group,
            "created_at": conversation.created_at,
            "escalated": escalated,
            "summary": conversation.summary(),
            "owner_account_id": conversation.owner_account_id,
        }

    def delete(self, conversation_id: str) -> Conversation | None:
        """Usuwa rozmowę (nagranie i Debug giną razem z obiektem)."""
        with self._lock:
            item = self._items.pop(conversation_id, None)
            if item is not None:
                item.detach_persistence()
                with self._db:
                    self._db.execute(
                        "DELETE FROM conversations WHERE conversation_id = ?", (conversation_id,)
                    )
        return item

    def delete_for_owner(self, owner_account_id: str) -> list[str]:
        """Usuwa wszystkie rozmowy konta; zwraca usunięte id."""
        ids = [
            cid
            for cid, item in list(self._items.items())
            if item.owner_account_id == owner_account_id
        ]
        for cid in ids:
            self.delete(cid)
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
                self.delete(cid)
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
                "doc_group": item.doc_group,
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


def _json_default(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if is_dataclass(value):
        return asdict(cast(Any, value))
    raise TypeError(f"unsupported conversation value: {type(value).__name__}")


def _classification_state(value: Any) -> dict[str, Any] | None:
    if value is None:
        return None
    if isinstance(value, Classification):
        return asdict(value)
    if isinstance(value, dict):
        return value
    raise TypeError("pending clarification classification must be Classification or dict")


def _conversation_state(item: Conversation) -> dict[str, Any]:
    return {
        "persona_id": item.persona_id,
        "profile_id": item.profile_id,
        "doc_group": item.doc_group,
        "ended": item.ended,
        "misunderstanding_count": item.misunderstanding_count,
        "product_id": item.product_id,
        "product_source": item.product_source,
        "mentioned_products": item.mentioned_products,
        "voice_fee_correction": item.voice_fee_correction,
        "pending_clarification": (
            {
                "question": item.pending_clarification.question,
                "bot_text": item.pending_clarification.bot_text,
                "classification": _classification_state(item.pending_clarification.classification),
            }
            if item.pending_clarification is not None
            else None
        ),
        "pending_offer": item.pending_offer,
        "live": item.live,
        "voice_mode": item.voice_mode,
        "last_voice_filler": item.last_voice_filler,
        "live_asks": item.live_asks,
        "transcript": [asdict(line) for line in item.transcript],
        "turns": [
            {
                "role": turn.role,
                "text": turn.text,
                "intent": turn.intent,
                "citations": [asdict(citation) for citation in turn.citations],
                "ragger_response": turn.ragger_response,
                "knowledge_answer": turn.knowledge_answer,
                "latency_ms": turn.latency_ms,
                "debug_trace": turn.debug_trace,
            }
            for turn in item.turns
        ],
    }


def _classification_from_state(value: dict[str, Any] | None) -> Classification | None:
    if value is None:
        return None
    raw = dict(value)
    raw["intents"] = tuple(raw.get("intents") or ())
    if raw.get("cost_usd") is not None:
        raw["cost_usd"] = Decimal(str(raw["cost_usd"]))
    return Classification(**raw)


def _conversation_from_row(row: sqlite3.Row) -> Conversation:
    state = json.loads(str(row["state_json"]))
    pending = state.get("pending_clarification")
    channel_value = str(row["channel"])
    if channel_value not in ("text", "voice"):
        raise ValueError("invalid conversation channel in database")
    conversation = Conversation(
        conversation_id=str(row["conversation_id"]),
        channel=cast(Channel, channel_value),
        persona_id=str(state["persona_id"]),
        profile_id=state.get("profile_id"),
        owner_account_id=str(row["owner_account_id"]),
        doc_group=str(state.get("doc_group") or "simplybot"),
        ended=bool(state.get("ended", False)),
        misunderstanding_count=int(state.get("misunderstanding_count", 0)),
        product_id=state.get("product_id"),
        product_source=state.get("product_source"),
        mentioned_products=list(state.get("mentioned_products") or []),
        voice_fee_correction=state.get("voice_fee_correction"),
        pending_clarification=(
            PendingClarification(
                question=str(pending["question"]),
                bot_text=str(pending["bot_text"]),
                classification=_classification_from_state(pending.get("classification")),
            )
            if pending is not None
            else None
        ),
        pending_offer=state.get("pending_offer"),
        live=bool(state.get("live", False)),
        voice_mode=state.get("voice_mode"),
        last_voice_filler=state.get("last_voice_filler"),
        live_asks=int(state.get("live_asks", 0)),
        created_at=str(row["created_at"]),
        transcript=[TranscriptLine(**line) for line in state.get("transcript", [])],
        turns=[
            StoredTurn(
                role=turn["role"],
                text=turn["text"],
                intent=turn.get("intent"),
                citations=tuple(CitationRef(**citation) for citation in turn.get("citations", [])),
                ragger_response=turn.get("ragger_response"),
                knowledge_answer=turn.get("knowledge_answer"),
                latency_ms=turn.get("latency_ms"),
                debug_trace=turn.get("debug_trace"),
            )
            for turn in state.get("turns", [])
        ],
        recording=bytes(row["recording"]) if row["recording"] is not None else None,
        recording_media_type=str(row["recording_media_type"]),
    )
    return conversation
