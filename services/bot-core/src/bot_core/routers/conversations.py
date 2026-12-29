"""Kontrakt tury dla czatu i głosu (ADR 0001 §2, D-78)."""

import logging
from collections.abc import AsyncIterator
from typing import Annotated, Any, Literal

import logbuffer
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from fastapi.responses import Response
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from bot_core import responder
from bot_core.accounts.deps import get_current_account
from bot_core.accounts.store import Account
from bot_core.bot_profile import account_voice
from bot_core.conversations import (
    Channel,
    Conversation,
    ConversationStore,
    citation_payload,
)
from bot_core.doc_groups import DocGroupStore
from bot_core.gateway_auth import require_gateway
from bot_core.persona import PersonaCatalog
from bot_core.retention import apply_retention
from bot_core.turns import TurnDeps, TurnEvent, run_turn

router = APIRouter(prefix="/v1/conversations", tags=["conversations"])

logger = logging.getLogger(__name__)

MAX_UTTERANCE_CHARS = 2000
MAX_RECORDING_BYTES = 8 * 1024 * 1024
RECORDING_MEDIA = "application/octet-stream"
Utterance = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_UTTERANCE_CHARS)
]


class NewConversation(BaseModel):
    channel: Channel
    persona_id: str | None = Field(default=None, max_length=64)
    profile_id: str | None = Field(default=None, max_length=64)
    # Tryb dla tej rozmowy głosowej; brak = domyślny z Ustawienia → Głos konta.
    voice_mode: Literal["chained_elevenlabs", "gemini_live"] | None = None
    # D-125: grupa dokumentów; brak = domyślna konta. Dostęp walidowany po stronie serwera.
    doc_group: str | None = Field(default=None, max_length=80)


class ConversationCreated(BaseModel):
    conversation_id: str
    greeting: str
    persona_id: str
    doc_group: str
    # Slot sesji (docs/products-catalog.md); przy create zawsze null.
    product_id: str | None = None


class TurnRequest(BaseModel):
    text: Utterance
    asr_confidence: float | None = Field(default=None, ge=0, le=1)
    client_latency_ms: dict[str, int] | None = Field(default=None)


class TtsLatency(BaseModel):
    """Czasy TTS mierzone przez bramkę głosową; tylko liczby z zamkniętej listy pól."""

    model_config = ConfigDict(extra="forbid")

    request_id: str = Field(min_length=1, max_length=64)
    tts_ms: int | None = Field(default=None, ge=0, le=600_000)
    tts_first_sentence_ms: int | None = Field(default=None, ge=0, le=600_000)
    tts_first_audio_ms: int | None = Field(default=None, ge=0, le=600_000)


def get_store(request: Request) -> ConversationStore:
    store: ConversationStore = request.app.state.store
    return store


def get_personas(request: Request) -> PersonaCatalog:
    catalog: PersonaCatalog = request.app.state.personas
    return catalog


def get_turn_deps(request: Request) -> TurnDeps:
    deps: TurnDeps = request.app.state.turn_deps
    return deps


def _purge(request: Request, store: ConversationStore) -> None:
    apply_retention(
        store,
        request.app.state.escalation_store,
        request.app.state.settings,
        flow_store=request.app.state.flow_engine.store,
    )


def get_open_conversation(
    conversation_id: str,
    request: Request,
    store: Annotated[ConversationStore, Depends(get_store)],
    account: Annotated[Account, Depends(get_current_account)],
) -> Conversation:
    """Rozstrzyga 404/409 przed startem strumienia SSE (potem statusu nie da się zmienić).

    Cudza rozmowa → ten sam 404 co nieistniejąca (D-83, frontend-spec §2.2).
    """
    _purge(request, store)
    conversation = store.get_owned(conversation_id, account.id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="conversation not found")
    if conversation.channel == "voice":
        require_gateway(request)
    if conversation.ended:
        raise HTTPException(status_code=409, detail="conversation ended")
    return conversation


def get_owned_conversation(
    conversation_id: str,
    request: Request,
    store: Annotated[ConversationStore, Depends(get_store)],
    account: Annotated[Account, Depends(get_current_account)],
) -> Conversation:
    _purge(request, store)
    conversation = store.get_owned(conversation_id, account.id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="conversation not found")
    return conversation


@router.post("", status_code=status.HTTP_201_CREATED)
def create_conversation(
    body: NewConversation,
    request: Request,
    store: Annotated[ConversationStore, Depends(get_store)],
    catalog: Annotated[PersonaCatalog, Depends(get_personas)],
    account: Annotated[Account, Depends(get_current_account)],
) -> ConversationCreated:
    if body.channel == "voice":
        require_gateway(request)
    persona = catalog.resolve(body.persona_id)
    if persona is None:
        raise HTTPException(status_code=422, detail="unknown persona_id")
    # F3: bez jawnego profile_id rozmowa bierze profil zapisany na koncie (potem domyślny).
    effective = account_voice.resolve(
        request.app.state.bot_profiles.catalog(),
        request.app.state.account_voice.get(account.id),
        body.profile_id,
    )
    if effective is None:
        raise HTTPException(status_code=422, detail="unknown profile_id")
    groups: DocGroupStore = request.app.state.doc_groups
    doc_group = body.doc_group or groups.default_for(account)
    if not groups.can_search(account, doc_group):
        raise HTTPException(status_code=404, detail="group_not_found")
    # OPS-02: przy nowej rozmowie czyścimy wygasłe (lazy retention).
    _purge(request, store)
    conversation = store.create(
        body.channel,
        persona.id,
        effective.profile.id,
        owner_account_id=account.id,
        doc_group=doc_group,
    )
    logbuffer.bind(conversation_id=conversation.conversation_id)
    logger.info("conversation created", extra={"stage": "conversation"})
    if body.channel == "voice":
        conversation.voice_mode = (
            body.voice_mode or request.app.state.account_voice.get(account.id).voice_mode
        )
    return ConversationCreated(
        conversation_id=conversation.conversation_id,
        greeting=responder.GREETING,
        persona_id=persona.id,
        doc_group=conversation.doc_group,
        product_id=conversation.product_id,
    )


class DocGroupChange(BaseModel):
    doc_group: str = Field(min_length=1, max_length=80)


@router.put("/{conversation_id}/doc-group")
def change_doc_group(
    body: DocGroupChange,
    request: Request,
    conversation: Annotated[Conversation, Depends(get_open_conversation)],
    account: Annotated[Account, Depends(get_current_account)],
) -> dict[str, str]:
    """Zmiana grupy w trakcie rozmowy; cudza/nieistniejąca grupa → 404 (D-125)."""
    groups: DocGroupStore = request.app.state.doc_groups
    if not groups.can_search(account, body.doc_group):
        raise HTTPException(status_code=404, detail="group_not_found")
    conversation.doc_group = body.doc_group
    return {"doc_group": conversation.doc_group}


@router.post("/{conversation_id}/turns", response_class=EventSourceResponse)
async def post_turn(
    body: TurnRequest,
    conversation: Annotated[Conversation, Depends(get_open_conversation)],
    deps: Annotated[TurnDeps, Depends(get_turn_deps)],
) -> AsyncIterator[ServerSentEvent]:
    async for event in run_turn(
        conversation, body.text, deps, client_latency_ms=body.client_latency_ms
    ):
        yield ServerSentEvent(event=event.kind, data=_payload(event, conversation))


def _payload(event: TurnEvent, conversation: Conversation) -> dict[str, Any]:
    if event.kind == "retract":
        return {}
    if event.kind != "final" or event.classification is None:
        return {"text": event.text}
    payload: dict[str, Any] = {
        "intent": event.classification.intent,
        "intents": list(event.classification.intents) or [event.classification.intent],
        "confidence": event.classification.confidence,
        "clarification_needed": event.classification.clarification_needed,
        "route": event.classification.route,
        "citations": [citation_payload(c) for c in event.citations],
        "end_conversation": event.end_conversation,
        "escalation_reason": event.escalation_reason,
        "ragger_response": event.ragger_response,
        "knowledge_answer": event.knowledge_answer,
        "product_id": conversation.product_id,
    }
    if event.latency_ms:
        payload["latency_ms"] = event.latency_ms
    return payload


@router.put("/{conversation_id}/turn-latency", status_code=status.HTTP_204_NO_CONTENT)
async def put_turn_latency(
    body: TtsLatency,
    conversation: Annotated[Conversation, Depends(get_owned_conversation)],
    deps: Annotated[TurnDeps, Depends(get_turn_deps)],
    request: Request,
) -> Response:
    """Dopisuje czasy TTS do śladu tury o tym `request_id` (kanał voice, tylko gateway)."""
    if conversation.channel != "voice":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="not a voice conversation")
    require_gateway(request)
    latency = body.model_dump(exclude={"request_id"}, exclude_none=True)
    for turn in reversed(conversation.turns):
        trace = turn.debug_trace
        if turn.role != "bot" or not trace or trace.get("request_id") != body.request_id:
            continue
        timing = dict(trace.get("timing") or {})
        timing["stages"] = {**(timing.get("stages") or {}), **latency}
        # Przypisanie (nie mutacja) uruchamia zapis rozmowy.
        turn.debug_trace = {**trace, "timing": timing}
        turn.latency_ms = {**(turn.latency_ms or {}), **latency}
        deps.tracer.tts_timing(conversation, body.request_id, latency)
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="turn not found")


@router.put("/{conversation_id}/recording", status_code=status.HTTP_204_NO_CONTENT)
async def put_recording(
    conversation: Annotated[Conversation, Depends(get_owned_conversation)],
    request: Request,
    content_type: Annotated[str | None, Header(alias="Content-Type")] = None,
) -> Response:
    """Nagranie audio z gateway (VA-08); tylko kanał voice i właściciel rozmowy."""
    if conversation.channel != "voice":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="not a voice conversation")
    require_gateway(request)
    body = await request.body()
    if len(body) > MAX_RECORDING_BYTES:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)
    if not body:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="empty recording")
    media = (content_type or RECORDING_MEDIA).split(";", 1)[0].strip() or RECORDING_MEDIA
    conversation.set_recording(body, media)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
