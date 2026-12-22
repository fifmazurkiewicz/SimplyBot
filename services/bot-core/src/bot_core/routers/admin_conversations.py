"""Podgląd rozmów dla admina (CORE-12) + RODO retencja/eksport/usuwanie (OPS-02)."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import Response

from bot_core.accounts.deps import require_admin
from bot_core.accounts.store import Account, AccountStore
from bot_core.config import Settings
from bot_core.conversations import (
    Channel,
    Conversation,
    ConversationStore,
    citation_payload,
)
from bot_core.escalation import EscalationStore
from bot_core.flows import FlowEngine
from bot_core.retention import apply_retention
from bot_core.tracing import langfuse_trace_url

router = APIRouter(prefix="/v1/admin", tags=["admin-conversations"])


def get_store(request: Request) -> ConversationStore:
    store: ConversationStore = request.app.state.store
    return store


def get_escalation_store(request: Request) -> EscalationStore:
    store: EscalationStore = request.app.state.escalation_store
    return store


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_accounts(request: Request) -> AccountStore:
    accounts: AccountStore = request.app.state.accounts
    return accounts


def get_flow_engine(request: Request) -> FlowEngine:
    engine: FlowEngine = request.app.state.flow_engine
    return engine


def _cascade_delete(
    conversation_id: str,
    store: ConversationStore,
    escalations: EscalationStore,
    flow_engine: FlowEngine,
) -> bool:
    removed = store.delete(conversation_id)
    if removed is None:
        return False
    escalations.delete_for_conversation(conversation_id)
    flow_engine.store.clear(conversation_id)
    return True


def _turn_payload(conversation: Conversation) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for turn in conversation.turns:
        item: dict[str, Any] = {"role": turn.role, "text": turn.text}
        if turn.intent is not None:
            item["intent"] = turn.intent
        if turn.citations:
            item["citations"] = [citation_payload(c) for c in turn.citations]
        if turn.ragger_response is not None:
            item["ragger_response"] = turn.ragger_response
        if turn.knowledge_answer is not None:
            item["knowledge_answer"] = turn.knowledge_answer
        if turn.latency_ms:
            item["latency_ms"] = turn.latency_ms
        items.append(item)
    return items


def _last_request_id(conversation: Conversation) -> str | None:
    for turn in reversed(conversation.turns):
        if isinstance(turn.debug_trace, dict) and turn.debug_trace.get("request_id"):
            return str(turn.debug_trace["request_id"])
    return None


def _debug_turns(conversation: Conversation) -> list[dict[str, Any]]:
    """Pary user→bot ze śladem Debug (D-105); ślad jest na turze bota."""
    items: list[dict[str, Any]] = []
    index = 0
    pending_user: dict[str, Any] | None = None
    for turn in conversation.turns:
        if turn.role == "user":
            pending_user = {"text": turn.text, "latency_ms": turn.latency_ms}
            continue
        item: dict[str, Any] = {
            "index": index,
            "user_text": pending_user["text"] if pending_user else "",
            "bot_text": turn.text,
            "intent": turn.intent,
            "debug": turn.debug_trace,
        }
        if pending_user and pending_user.get("latency_ms"):
            item["user_latency_ms"] = pending_user["latency_ms"]
        if turn.latency_ms:
            item["latency_ms"] = turn.latency_ms
        items.append(item)
        index += 1
        pending_user = None
    return items


def _purge(
    store: ConversationStore,
    escalations: EscalationStore,
    settings: Settings,
    flow_engine: FlowEngine,
) -> dict[str, Any]:
    return apply_retention(store, escalations, settings, flow_store=flow_engine.store)


@router.get("/conversations")
def list_conversations(
    store: Annotated[ConversationStore, Depends(get_store)],
    escalations: Annotated[EscalationStore, Depends(get_escalation_store)],
    settings: Annotated[Settings, Depends(get_settings)],
    flow_engine: Annotated[FlowEngine, Depends(get_flow_engine)],
    _admin: Annotated[Account, Depends(require_admin)],
    channel: Annotated[Channel | None, Query()] = None,
) -> dict[str, Any]:
    _purge(store, escalations, settings, flow_engine)
    escalated_ids = escalations.conversation_ids()
    return {
        "conversations": [
            store.as_list_item(item, escalated=item.conversation_id in escalated_ids)
            for item in store.list_newest(channel=channel)
        ]
    }


@router.get("/conversations/{conversation_id}")
def get_conversation(
    conversation_id: str,
    store: Annotated[ConversationStore, Depends(get_store)],
    escalations: Annotated[EscalationStore, Depends(get_escalation_store)],
    settings: Annotated[Settings, Depends(get_settings)],
    flow_engine: Annotated[FlowEngine, Depends(get_flow_engine)],
    _admin: Annotated[Account, Depends(require_admin)],
) -> dict[str, Any]:
    _purge(store, escalations, settings, flow_engine)
    conversation = store.get(conversation_id)
    if conversation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="conversation not found")
    ticket = escalations.for_conversation(conversation_id)
    body: dict[str, Any] = {
        "conversation_id": conversation.conversation_id,
        "channel": conversation.channel,
        "voice_mode": conversation.voice_mode,
        "created_at": conversation.created_at,
        "ended": conversation.ended,
        "escalated": ticket is not None,
        "turns": _turn_payload(conversation),
        "trace_id": conversation.conversation_id,
        "owner_account_id": conversation.owner_account_id,
    }
    if ticket is not None:
        body["escalation_reason"] = ticket.reason
    # Ślady są per tura; link prowadzi do ostatniej (pozostałe: ta sama sesja w Langfuse).
    url = langfuse_trace_url(settings, _last_request_id(conversation))
    if url is not None:
        body["langfuse_url"] = url
    body["has_recording"] = conversation.recording is not None
    return body


@router.get("/conversations/{conversation_id}/debug")
def get_conversation_debug(
    conversation_id: str,
    store: Annotated[ConversationStore, Depends(get_store)],
    escalations: Annotated[EscalationStore, Depends(get_escalation_store)],
    settings: Annotated[Settings, Depends(get_settings)],
    flow_engine: Annotated[FlowEngine, Depends(get_flow_engine)],
    _admin: Annotated[Account, Depends(require_admin)],
) -> dict[str, Any]:
    """Ślad Debug per tura (D-105). Tylko admin; retencja = rozmowa (OPS-02)."""
    _purge(store, escalations, settings, flow_engine)
    conversation = store.get(conversation_id)
    if conversation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="conversation not found")
    return {
        "conversation_id": conversation.conversation_id,
        "channel": conversation.channel,
        "voice_mode": conversation.voice_mode,
        "created_at": conversation.created_at,
        "product_id": conversation.product_id,
        "profile_id": conversation.profile_id,
        "turns": _debug_turns(conversation),
    }


@router.get("/conversations/{conversation_id}/recording")
def get_recording(
    conversation_id: str,
    store: Annotated[ConversationStore, Depends(get_store)],
    escalations: Annotated[EscalationStore, Depends(get_escalation_store)],
    settings: Annotated[Settings, Depends(get_settings)],
    flow_engine: Annotated[FlowEngine, Depends(get_flow_engine)],
    _admin: Annotated[Account, Depends(require_admin)],
) -> Response:
    _purge(store, escalations, settings, flow_engine)
    conversation = store.get(conversation_id)
    if conversation is None or conversation.recording is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="recording not found")
    return Response(content=conversation.recording, media_type=conversation.recording_media_type)


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(
    conversation_id: str,
    store: Annotated[ConversationStore, Depends(get_store)],
    escalations: Annotated[EscalationStore, Depends(get_escalation_store)],
    flow_engine: Annotated[FlowEngine, Depends(get_flow_engine)],
    _admin: Annotated[Account, Depends(require_admin)],
) -> None:
    """Usunięcie rozmowy na żądanie (admin / RODO): nagranie, Debug, eskalacja, flow."""
    if not _cascade_delete(conversation_id, store, escalations, flow_engine):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="conversation not found")


@router.post("/retention/purge")
def purge_retention(
    store: Annotated[ConversationStore, Depends(get_store)],
    escalations: Annotated[EscalationStore, Depends(get_escalation_store)],
    settings: Annotated[Settings, Depends(get_settings)],
    flow_engine: Annotated[FlowEngine, Depends(get_flow_engine)],
    _admin: Annotated[Account, Depends(require_admin)],
) -> dict[str, Any]:
    """Jawne uruchomienie retencji (OPS-02)."""
    stats = _purge(store, escalations, settings, flow_engine)
    # Nie zwracaj listy id w API (szum); zostaw liczniki.
    return {
        "ok": True,
        # Stary klucz odpowiedzi zostaje dla kompatybilności API; wartość dotyczy rozmowy.
        "retention_transcript_days": settings.conversation_retention_days,
        "conversation_retention_days": settings.conversation_retention_days,
        "retention_recording_days": settings.retention_recording_days,
        "conversations_removed": stats["conversations_removed"],
        "recordings_cleared": stats["recordings_cleared"],
        "escalations_removed": stats["escalations_removed"],
    }


@router.get("/accounts/{account_id}/data-export")
def export_account_data(
    account_id: str,
    store: Annotated[ConversationStore, Depends(get_store)],
    escalations: Annotated[EscalationStore, Depends(get_escalation_store)],
    accounts: Annotated[AccountStore, Depends(get_accounts)],
    settings: Annotated[Settings, Depends(get_settings)],
    flow_engine: Annotated[FlowEngine, Depends(get_flow_engine)],
    _admin: Annotated[Account, Depends(require_admin)],
) -> dict[str, Any]:
    """Eksport danych rozmów konta (RODO). Bez rozmów innych kont."""
    _purge(store, escalations, settings, flow_engine)
    if accounts.get_by_id(account_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="account not found")
    payload = store.export_for_owner(account_id)
    # Eskalacje tylko dla wyeksportowanych rozmów tego konta.
    owned_ids = {c["conversation_id"] for c in payload["conversations"]}
    payload["escalations"] = [
        record.as_dict() for record in escalations.all() if record.conversation_id in owned_ids
    ]
    return payload


@router.delete("/accounts/{account_id}/conversations", status_code=status.HTTP_200_OK)
def delete_account_conversations(
    account_id: str,
    store: Annotated[ConversationStore, Depends(get_store)],
    escalations: Annotated[EscalationStore, Depends(get_escalation_store)],
    accounts: Annotated[AccountStore, Depends(get_accounts)],
    flow_engine: Annotated[FlowEngine, Depends(get_flow_engine)],
    _admin: Annotated[Account, Depends(require_admin)],
) -> dict[str, Any]:
    """Usunięcie wszystkich rozmów konta na żądanie (admin / RODO)."""
    if accounts.get_by_id(account_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="account not found")
    deleted = store.delete_for_owner(account_id)
    for cid in deleted:
        escalations.delete_for_conversation(cid)
        flow_engine.store.clear(cid)
    return {"ok": True, "deleted_conversation_ids": deleted}
