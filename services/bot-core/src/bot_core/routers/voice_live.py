"""Gemini Live (D-109): sesja, narzędzie `ask_simplybot` i transkrypty rozmowy głosowej.

Przeglądarka rozmawia z Gemini bezpośrednio (token efemeryczny), a wiedza i dopytywanie idą
tą samą ścieżką co tura tekstowa (`run_turn`: produkt D-106, Ragger, cytaty). Prefiks `/v1/live`
(nie `/v1/voice`, bo ten idzie do voice gateway). Autoryzacja: sesja konta + CSRF; rozmowy
`live` nie wymagają tokenu gateway, a zwykłe rozmowy głosowe nie są tu dostępne.
"""

from __future__ import annotations

import logging
import time
from collections import deque
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field, StringConstraints

from bot_core import gemini_live, responder
from bot_core.accounts.deps import get_current_account
from bot_core.accounts.store import Account
from bot_core.answer import spoken_source_name
from bot_core.bot_profile import account_voice
from bot_core.conversations import Conversation, ConversationStore
from bot_core.doc_groups import DocGroupStore
from bot_core.redaction import redact
from bot_core.routers.conversations import MAX_UTTERANCE_CHARS, get_store, get_turn_deps
from bot_core.routers.voice_settings import LiveSettingsBody
from bot_core.turns import TurnDeps, run_turn

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/live", tags=["voice-live"])

# Limity nadużyć: tokeny kosztują, a narzędzie uruchamia płatny klasyfikator i Raggera.
SESSIONS_PER_MINUTE = 6
MAX_ASKS_PER_CALL = 40
MAX_TRANSCRIPT_LINES_PER_CALL = 200
CALL_GRACE_S = 15
Text = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_UTTERANCE_CHARS)
]

_recent_sessions: dict[str, deque[float]] = {}


class LiveSession(BaseModel):
    conversation_id: str
    token: str
    model: str
    expires_at: str
    max_call_s: int
    system_instruction: str
    tool: dict[str, object]
    # Wszystkie narzędzia zablokowane w tokenie (ask_simplybot + end_call); `tool` dla zgodności.
    tools: list[dict[str, object]] = Field(default_factory=list)
    greeting: str
    # Ustawienia blokowane w tokenie; klient łączy się dokładnie z nimi (D-127).
    speech_config: dict[str, object] | None = None
    realtime_input_config: dict[str, object] | None = None
    enable_affective_dialog: bool | None = None
    proactivity: dict[str, object] | None = None
    temperature: float | None = None


class SessionBody(BaseModel):
    """Profil bota dla tej rozmowy (null = z ustawień konta / domyślny)."""

    profile_id: str | None = Field(default=None, max_length=64)
    doc_group: str | None = Field(default=None, max_length=80)
    # „Ustawienia tej rozmowy” — nadpisują zapisane na koncie; tylko biała lista (extra=forbid).
    live: LiveSettingsBody | None = None


class AskBody(BaseModel):
    query: Text


class AskResult(BaseModel):
    answer: str
    clarification_needed: bool
    end_conversation: bool
    escalated: bool
    sources: list[str] = Field(default_factory=list)


class TranscriptBody(BaseModel):
    role: Literal["user", "bot"]
    text: Text


def _throttle(account_id: str) -> None:
    now = time.monotonic()
    window = _recent_sessions.setdefault(account_id, deque())
    while window and now - window[0] > 60:
        window.popleft()
    if len(window) >= SESSIONS_PER_MINUTE:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="too many calls")
    window.append(now)


def _owned_live(
    conversation_id: str, request: Request, store: ConversationStore, account: Account
) -> Conversation:
    conversation = store.get_owned(conversation_id, account.id)
    # Cudza/nieistniejąca/zwykła rozmowa → ten sam 404 (D-83).
    if conversation is None or not conversation.live:
        raise HTTPException(status_code=404, detail="conversation not found")
    limit = request.app.state.settings.voice_max_call_s + CALL_GRACE_S
    if time.time() - _created_epoch(conversation) > limit:
        raise HTTPException(status_code=409, detail="call limit reached")
    return conversation


def _live_conversation(
    conversation_id: str,
    request: Request,
    store: Annotated[ConversationStore, Depends(get_store)],
    account: Annotated[Account, Depends(get_current_account)],
) -> Conversation:
    conversation = _owned_live(conversation_id, request, store, account)
    if conversation.ended:
        raise HTTPException(status_code=409, detail="conversation ended")
    return conversation


def _live_conversation_any(
    conversation_id: str,
    request: Request,
    store: Annotated[ConversationStore, Depends(get_store)],
    account: Annotated[Account, Depends(get_current_account)],
) -> Conversation:
    """Jak `_live_conversation`, ale także po zakończeniu: pożegnanie musi się jeszcze zapisać."""
    return _owned_live(conversation_id, request, store, account)


def _created_epoch(conversation: Conversation) -> float:
    return datetime.fromisoformat(conversation.created_at).timestamp()


@router.post("/sessions", status_code=status.HTTP_201_CREATED)
def create_live_session(
    request: Request,
    store: Annotated[ConversationStore, Depends(get_store)],
    account: Annotated[Account, Depends(get_current_account)],
    body: SessionBody | None = None,
) -> LiveSession:
    settings = request.app.state.settings
    api_key = settings.gemini_api_key.get_secret_value()
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"error": {"code": "gemini_not_configured"}},
        )
    _throttle(account.id)
    persona = request.app.state.personas.resolve(None)
    effective = account_voice.resolve(
        request.app.state.bot_profiles.catalog(),
        request.app.state.account_voice.get(account.id),
        body.profile_id if body else None,
    )
    if persona is None or effective is None:
        raise HTTPException(status_code=422, detail="unknown persona or profile_id")
    groups: DocGroupStore = request.app.state.doc_groups
    doc_group = (body.doc_group if body and body.doc_group else None) or groups.default_for(account)
    if not groups.can_search(account, doc_group):
        raise HTTPException(status_code=404, detail="group_not_found")
    saved = request.app.state.account_voice.get(account.id).live
    live_settings = saved.merged(body.live.to_settings() if body and body.live else None)
    admin = gemini_live.LiveAdminOptions(
        temperature=effective.profile.live_temperature,
        affective_dialog=effective.profile.live_affective_dialog,
        proactive_audio=effective.profile.live_proactive_audio,
    )
    try:
        minted = gemini_live.mint_token(
            api_key,
            settings.gemini_live_model,
            max_call_s=settings.voice_max_call_s,
            settings=live_settings,
            admin=admin,
            default_language=settings.gemini_live_language,
        )
    except gemini_live.LiveTokenError as exc:
        logger.warning("gemini live token failed: %s", exc)  # tylko kod, bez treści providera
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"error": {"code": "gemini_token_failed"}},
        ) from exc
    conversation = store.create(
        "voice",
        persona.id,
        effective.profile.id,
        owner_account_id=account.id,
        doc_group=doc_group,
    )
    conversation.live = True
    conversation.voice_mode = "gemini_live"
    setup = gemini_live.live_config(
        settings.gemini_live_model,
        live_settings,
        admin,
        default_language=settings.gemini_live_language,
    )
    generation = setup["generationConfig"]
    return LiveSession(
        speech_config=generation.get("speechConfig"),
        realtime_input_config=setup.get("realtimeInputConfig"),
        enable_affective_dialog=setup.get("enableAffectiveDialog"),
        proactivity=setup.get("proactivity"),
        temperature=generation.get("temperature"),
        conversation_id=conversation.conversation_id,
        token=minted["token"],
        model=settings.gemini_live_model.removeprefix("models/"),
        expires_at=minted["expires_at"],
        max_call_s=settings.voice_max_call_s,
        system_instruction=gemini_live.system_instruction(live_settings.pace),
        tool=gemini_live.TOOL_DECLARATION,
        tools=list(gemini_live.TOOL_DECLARATIONS),
        greeting=responder.GREETING,
    )


class LiveOptionsOut(BaseModel):
    voices: list[str]
    languages: list[str]
    silence_ms_min: int
    silence_ms_max: int
    capabilities: dict[str, bool]
    audition_url: str


@router.get("/options")
def live_options(
    request: Request,
    _account: Annotated[Account, Depends(get_current_account)],
) -> LiveOptionsOut:
    """Biała lista dla UI. Próbek audio API nie udostępnia — link do odsłuchu w AI Studio."""
    model = request.app.state.settings.gemini_live_model
    return LiveOptionsOut(
        voices=list(gemini_live.VOICES),
        languages=list(gemini_live.LANGUAGES),
        silence_ms_min=gemini_live.SILENCE_MS_RANGE[0],
        silence_ms_max=gemini_live.SILENCE_MS_RANGE[1],
        capabilities=gemini_live.capabilities(model),
        audition_url="https://aistudio.google.com/live",
    )


@router.post("/{conversation_id}/ask")
async def ask_simplybot(
    body: AskBody,
    conversation: Annotated[Conversation, Depends(_live_conversation)],
    deps: Annotated[TurnDeps, Depends(get_turn_deps)],
) -> AskResult:
    """Narzędzie modelu Live: ta sama tura co czat (D-106, Ragger, cytaty)."""
    if conversation.live_asks >= MAX_ASKS_PER_CALL:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="too many asks")
    conversation.live_asks += 1
    sentences: list[str] = []
    final = None
    async for event in run_turn(conversation, body.query, deps):
        if event.kind == "sentence" and event.text:
            sentences.append(event.text)
        elif event.kind == "final":
            final = event
    classification = final.classification if final is not None else None
    sources = {spoken_source_name(c.title) for c in (final.citations if final else ()) if c.title}
    return AskResult(
        answer=" ".join(sentences),
        clarification_needed=bool(classification and classification.clarification_needed),
        end_conversation=bool(final and final.end_conversation),
        escalated=bool(final and final.escalation_reason),
        sources=sorted(sources),
    )


@router.post("/{conversation_id}/transcript", status_code=status.HTTP_204_NO_CONTENT)
def add_transcript(
    body: TranscriptBody,
    conversation: Annotated[Conversation, Depends(_live_conversation_any)],
    deps: Annotated[TurnDeps, Depends(get_turn_deps)],
) -> None:
    """Zapis tego, co faktycznie padło głosem (STT/TTS Gemini); widoczne w Rozmowy/Debug."""
    if len(conversation.turns) >= MAX_TRANSCRIPT_LINES_PER_CALL * 2:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="too many lines")
    conversation.add_stored_turn(body.role, redact(body.text), intent="live_speech")
    deps.tracer.speech(conversation, body.role, body.text)


@router.post("/{conversation_id}/end", status_code=status.HTTP_204_NO_CONTENT)
def end_call(
    conversation: Annotated[Conversation, Depends(_live_conversation_any)],
) -> None:
    """Narzędzie `end_call`: model zakończył rozmowę po pożegnaniu klienta (idempotentne)."""
    conversation.mark_ended(True)
