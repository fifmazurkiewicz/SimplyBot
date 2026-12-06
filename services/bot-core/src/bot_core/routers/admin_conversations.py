"""Podgląd rozmów dla admina (CORE-12) — tylko API, bez UI."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import Response

from bot_core.accounts.deps import require_admin
from bot_core.accounts.store import Account
from bot_core.config import Settings
from bot_core.conversations import Channel, Conversation, ConversationStore
from bot_core.escalation import EscalationStore
from bot_core.tracing import langfuse_trace_url

router = APIRouter(prefix="/v1/admin/conversations", tags=["admin-conversations"])


def get_store(request: Request) -> ConversationStore:
    store: ConversationStore = request.app.state.store
    return store


def get_escalation_store(request: Request) -> EscalationStore:
    store: EscalationStore = request.app.state.escalation_store
    return store


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def _turn_payload(conversation: Conversation) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for turn in conversation.turns:
        item: dict[str, Any] = {"role": turn.role, "text": turn.text}
        if turn.intent is not None:
            item["intent"] = turn.intent
        if turn.citations:
            item["citations"] = [
                {"doc_id": c.doc_id, "title": c.title, "locator": c.locator} for c in turn.citations
            ]
        if turn.ragger_response is not None:
            item["ragger_response"] = turn.ragger_response
        if turn.knowledge_answer is not None:
            item["knowledge_answer"] = turn.knowledge_answer
        if turn.latency_ms:
            item["latency_ms"] = turn.latency_ms
        items.append(item)
    return items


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


@router.get("")
def list_conversations(
    store: Annotated[ConversationStore, Depends(get_store)],
    escalations: Annotated[EscalationStore, Depends(get_escalation_store)],
    _admin: Annotated[Account, Depends(require_admin)],
    channel: Annotated[Channel | None, Query()] = None,
) -> dict[str, Any]:
    escalated_ids = escalations.conversation_ids()
    return {
        "conversations": [
            store.as_list_item(item, escalated=item.conversation_id in escalated_ids)
            for item in store.list_newest(channel=channel)
        ]
    }


@router.get("/{conversation_id}")
def get_conversation(
    conversation_id: str,
    store: Annotated[ConversationStore, Depends(get_store)],
    escalations: Annotated[EscalationStore, Depends(get_escalation_store)],
    settings: Annotated[Settings, Depends(get_settings)],
    _admin: Annotated[Account, Depends(require_admin)],
) -> dict[str, Any]:
    conversation = store.get(conversation_id)
    if conversation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="conversation not found")
    ticket = escalations.for_conversation(conversation_id)
    body: dict[str, Any] = {
        "conversation_id": conversation.conversation_id,
        "channel": conversation.channel,
        "created_at": conversation.created_at,
        "ended": conversation.ended,
        "escalated": ticket is not None,
        "turns": _turn_payload(conversation),
        "trace_id": conversation.conversation_id,
    }
    if ticket is not None:
        body["escalation_reason"] = ticket.reason
    url = langfuse_trace_url(settings, conversation.conversation_id)
    if url is not None:
        body["langfuse_url"] = url
    body["has_recording"] = conversation.recording is not None
    return body


@router.get("/{conversation_id}/debug")
def get_conversation_debug(
    conversation_id: str,
    store: Annotated[ConversationStore, Depends(get_store)],
    _admin: Annotated[Account, Depends(require_admin)],
) -> dict[str, Any]:
    """Ślad Debug per tura (D-105). Tylko admin; te same dane testowe / retencja co rozmowy."""
    conversation = store.get(conversation_id)
    if conversation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="conversation not found")
    return {
        "conversation_id": conversation.conversation_id,
        "channel": conversation.channel,
        "created_at": conversation.created_at,
        "product_id": conversation.product_id,
        "profile_id": conversation.profile_id,
        "turns": _debug_turns(conversation),
    }


@router.get("/{conversation_id}/recording")
def get_recording(
    conversation_id: str,
    store: Annotated[ConversationStore, Depends(get_store)],
    _admin: Annotated[Account, Depends(require_admin)],
) -> Response:
    conversation = store.get(conversation_id)
    if conversation is None or conversation.recording is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="recording not found")
    return Response(content=conversation.recording, media_type=conversation.recording_media_type)
