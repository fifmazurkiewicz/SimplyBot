"""WebSocket audio gateway (VA-02). Protokół: `docs/voice-gateway.md`."""

from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, aclosing, asynccontextmanager, suppress
from dataclasses import dataclass, replace
from secrets import compare_digest
from typing import Any, Literal

import httpx
import logbuffer
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field, ValidationError

from voice_gateway.bot_client import (
    BotCoreClient,
    BotCoreError,
    CallerSession,
    ProfileVoice,
)
from voice_gateway.config import Settings
from voice_gateway.latency import VoiceTurnLatency
from voice_gateway.pcm_frames import iter_pcm16_frames
from voice_gateway.recording import SessionRecording
from voice_gateway.speech import (
    STT_MAX_AUDIO_BYTES,
    SpeechError,
    SttEngine,
    SttStream,
    Transcript,
    TtsEngine,
    build_stt,
    build_tts,
)
from voice_gateway.utterance_end import VadState
from voice_gateway.voices import Voice, VoiceCatalog, VoiceCheckError, to_json
from voice_gateway.ws_session import InboundHub, pump_inbound, speak_with_barge, text_kind

log = logging.getLogger("voice_gateway")

CLOSE_NORMAL = 1000
CLOSE_POLICY = 1008
CLOSE_TOO_BIG = 1009
CLOSE_INTERNAL = 1011

FINAL_FIELDS = ("intent", "route", "end_conversation", "escalation_reason", "latency_ms")
# Audio sprzed progu VAD dosyłane do STT, żeby nie ucinać początku wypowiedzi (~500 ms).
PREROLL_BYTES = 16000
# Po limicie czasu: dokończ bieżące zdanie, potem ta fraza (bez treści z LLM).
CALL_LIMIT_GOODBYE = "Minął limit czasu rozmowy. Dziękuję za rozmowę. Do usłyszenia."


class _NoTransportDebug(logging.Filter):
    """Uvicorn/websockets DEBUG i ASGI TRACE ujawniają audio, tekst i cookie."""

    def filter(self, record: logging.LogRecord) -> bool:
        return record.levelno >= logging.INFO


class StartMessage(BaseModel):
    type: str
    csrf_token: str = Field(min_length=1, max_length=256)
    persona_id: str | None = Field(default=None, max_length=64)
    profile_id: str | None = Field(default=None, max_length=64)
    # Per rozmowa; bot-core zapisze po merge ścieżki Gemini (claude).
    voice_mode: str | None = Field(default=None, max_length=64)
    # D-125: grupa dokumentów; bot-core waliduje dostęp konta (gateway tylko przekazuje).
    doc_group: str | None = Field(default=None, max_length=80)
    # Nadpisania tylko tej rozmowy: brak pola = ustawienia konta, null = wartości z profilu.
    elevenlabs_voice_id: str | None = Field(default=None, max_length=128)
    speech_rate: float | None = Field(default=None, ge=0.5, le=2.0, allow_inf_nan=False)


@dataclass
class _TurnOutcome:
    kind: Literal["done", "end_conversation", "barged", "call_limit"]
    barged_transcript: Transcript | None = None


def _call_expired(deadline: float) -> bool:
    return time.monotonic() >= deadline


def _grace_over(deadline: float, grace_s: float) -> bool:
    """Odpowiedź w toku wolno dokończyć do `deadline + grace`; dopiero potem pożegnanie."""
    return time.monotonic() >= deadline + grace_s


def create_app(
    settings: Settings | None = None,
    *,
    stt: SttEngine | None = None,
    tts: TtsEngine | None = None,
    http: httpx.AsyncClient | None = None,
    elevenlabs_http: httpx.AsyncClient | None = None,
) -> FastAPI:
    for name in (
        "uvicorn.error",
        "uvicorn.asgi",
        "websockets.server",
        "httpcore.http11",
        "httpcore.http2",
        "httpcore.connection",
        "httpcore.proxy",
        "httpcore.socks",
    ):
        transport_log = logging.getLogger(name)
        if not any(isinstance(f, _NoTransportDebug) for f in transport_log.filters):
            transport_log.addFilter(_NoTransportDebug())
    cfg = settings or Settings()
    log_buffer = logbuffer.install()
    logbuffer.register_secrets(
        [cfg.service_token.get_secret_value(), cfg.elevenlabs_api_key.get_secret_value()]
    )
    stt_engine = stt or build_stt(cfg)
    tts_engine = tts or build_tts(cfg)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        client = http or httpx.AsyncClient(
            base_url=cfg.bot_core_url, timeout=cfg.bot_core_timeout_s
        )
        app.state.bot = BotCoreClient(client, gateway_token=cfg.service_token.get_secret_value())
        try:
            yield
        finally:
            if http is None:
                await client.aclose()

    app = FastAPI(title="SimplyBot voice gateway", lifespan=lifespan)
    app.add_middleware(logbuffer.RequestContextMiddleware)

    @app.get("/internal/logs")
    def internal_logs(
        request: Request,
        level: str | None = None,
        q: str | None = None,
        conversation_id: str | None = None,
        request_id: str | None = None,
        limit: int = 200,
    ) -> dict[str, Any]:
        """Tylko dla bot-core (konsola admina); przeglądarka nie ma tu wstępu."""
        _require_internal(request, cfg.service_token.get_secret_value())
        items = log_buffer.query(
            limit=limit,
            level=level,
            q=q,
            conversation_id=conversation_id,
            request_id=request_id,
        )
        return {"items": items}

    catalog = VoiceCatalog(cfg.elevenlabs_api_key.get_secret_value(), http=elevenlabs_http)

    @app.get("/v1/voice/voices")
    async def voices(request: Request) -> dict[str, Any]:
        """Głosy do wyboru w ustawieniach; wymaga sesji (cookie sprawdza bot-core)."""
        cookie = request.headers.get("cookie")
        if not cookie:
            raise HTTPException(status_code=401)
        try:
            profiles = await app.state.bot.profile_voices(cookie)
        except BotCoreError as exc:
            raise HTTPException(
                status_code=exc.status if exc.status in (401, 403) else 502
            ) from exc
        listed = await catalog.list()
        if listed:
            return {"source": "elevenlabs", "voices": to_json(listed)}
        # Bez klucza lub przy awarii dostawcy: głosy z profili bota (bez próbek).
        seen: set[str] = set()
        fallback = []
        for p in profiles:
            if p.elevenlabs_voice_id and p.elevenlabs_voice_id not in seen:
                seen.add(p.elevenlabs_voice_id)
                fallback.append(Voice(p.elevenlabs_voice_id, p.name or p.profile_id, "", None))
        return {"source": "profiles", "voices": to_json(fallback)}

    @app.get("/v1/voice/voices/{voice_id}")
    async def check_voice(voice_id: str, request: Request) -> dict[str, Any]:
        """Weryfikacja ręcznie podanego ID głosu; wymaga sesji."""
        cookie = request.headers.get("cookie")
        if not cookie:
            raise HTTPException(status_code=401)
        try:
            await app.state.bot.profile_voices(cookie)
        except BotCoreError as exc:
            raise HTTPException(
                status_code=exc.status if exc.status in (401, 403) else 502
            ) from exc
        try:
            voice = await catalog.check(voice_id, cookie)
        except VoiceCheckError as exc:
            raise HTTPException(status_code=exc.status, detail={"code": exc.code}) from exc
        return to_json([voice])[0]

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.websocket("/v1/voice/ws")
    async def voice_ws(ws: WebSocket) -> None:
        # Sesja jest w cookie → bez zaufanego Origin odrzucamy już w handshake.
        if ws.headers.get("origin") not in cfg.allowed_origins or not ws.headers.get("cookie"):
            await ws.close(code=CLOSE_POLICY)
            return
        await ws.accept()
        with suppress(WebSocketDisconnect), logbuffer.log_context(route="/v1/voice/ws"):
            try:
                async with AsyncExitStack() as speech_stack:
                    await _serve(
                        ws,
                        cfg,
                        app.state.bot,
                        stt_engine,
                        tts_engine,
                        speech_stack,
                        voice_from_bot_core=tts is None,
                        catalog=catalog,
                    )
            except SpeechError as exc:
                log.warning("speech provider unavailable reason=%s", exc.reason)
                # Jawny slug do UI; transportowe `stt_*:Exc` / `tts_*:Exc` też idą jako code.
                code = (
                    exc.reason
                    if exc.reason and exc.reason != "unspecified"
                    else "speech_unavailable"
                )
                await _fail(ws, code, CLOSE_INTERNAL)

    return app


def _require_internal(request: Request, token: str) -> None:
    """Z tokenem usług: tylko on. Bez tokenu (lokalne demo): tylko loopback i nie z przeglądarki."""
    if "origin" in request.headers or any(h.startswith("sec-fetch-") for h in request.headers):
        raise HTTPException(status_code=403)
    if token:
        supplied = request.headers.get("x-gateway-token", "")
        if not compare_digest(supplied.encode(), token.encode()):
            raise HTTPException(status_code=403)
    elif request.client is None or request.client.host not in ("127.0.0.1", "::1", "testclient"):
        raise HTTPException(status_code=403)


async def _serve(
    ws: WebSocket,
    cfg: Settings,
    bot: BotCoreClient,
    stt: SttEngine,
    tts: TtsEngine,
    speech_stack: AsyncExitStack,
    *,
    voice_from_bot_core: bool = True,
    catalog: VoiceCatalog,
) -> None:
    start = await _read_start(ws)
    if start is None:
        await _fail(ws, "invalid_start", CLOSE_POLICY)
        return
    session = CallerSession(cookie=ws.headers["cookie"], csrf_token=start.csrf_token)
    # F3: profil, głos i tempo zawsze z bot-core (konto > profil); env to tylko fallback głosu.
    try:
        voice = await bot.voice_settings(session, start.profile_id)
    except BotCoreError as exc:
        await _fail_bot(ws, exc)
        return
    try:
        voice = await _apply_overrides(start, voice, session, bot, catalog)
    except BotCoreError as exc:
        await _fail_bot(ws, exc)
        return
    except VoiceCheckError as exc:
        await _fail(ws, exc.code, CLOSE_POLICY)
        return
    if voice_from_bot_core:  # wstrzyknięty silnik (testy/osadzenie) zostaje bez zmian
        tts = build_tts(
            cfg,
            elevenlabs_voice_id=voice.elevenlabs_voice_id or None,
            speech_rate=voice.speech_rate,
        )
    try:
        created = await bot.create_conversation(
            session,
            start.persona_id,
            voice.profile_id,
            voice_mode=start.voice_mode,
            doc_group=start.doc_group,
        )
    except BotCoreError as exc:
        await _fail_bot(ws, exc)
        return
    hub = InboundHub()
    pump = asyncio.create_task(pump_inbound(ws, hub))
    recording = SessionRecording()
    conversation_id = created.conversation_id
    logbuffer.bind(conversation_id=conversation_id)
    log.info("voice session started", extra={"stage": "session"})
    # Limit całej rozmowy od `ready` (ostatnie ~10 s przed limitem nic nie przerywamy).
    call_deadline = time.monotonic() + cfg.max_call_s
    try:
        await ws.send_json(
            {
                "type": "ready",
                "conversation_id": conversation_id,
                "max_call_s": cfg.max_call_s,
            }
        )
        await _speak_blocking(ws, tts, "sentence", created.greeting, recording, cfg)
        if _call_expired(call_deadline):
            await _farewell_and_close(ws, tts, recording, cfg)
            return

        utterances = 0
        pending: Transcript | None = None
        while not hub.disconnected:
            if _call_expired(call_deadline):
                await _farewell_and_close(ws, tts, recording, cfg)
                return
            turn_latency = VoiceTurnLatency()
            transcript = pending or await _collect_utterance(
                ws,
                hub,
                cfg,
                stt,
                speech_stack,
                utterances,
                turn_latency,
                recording,
                deadline=call_deadline,
            )
            pending = None
            if hub.disconnected:
                return
            if transcript is None:
                if _call_expired(call_deadline):
                    await _farewell_and_close(ws, tts, recording, cfg)
                else:
                    await ws.close(code=CLOSE_NORMAL)
                return
            if not transcript.text:
                await ws.send_json({"type": "error", "code": "empty_utterance"})
                continue
            utterances += 1
            await ws.send_json(
                {
                    "type": "transcript",
                    "text": transcript.text,
                    "confidence": transcript.confidence,
                }
            )
            try:
                while not hub.disconnected:
                    outcome = await _run_turn(
                        ws,
                        hub,
                        cfg,
                        bot,
                        tts,
                        stt,
                        speech_stack,
                        session,
                        conversation_id,
                        transcript.text,
                        transcript.confidence,
                        utterances,
                        turn_latency,
                        recording,
                        deadline=call_deadline,
                    )
                    if outcome.kind == "end_conversation":
                        await ws.close(code=CLOSE_NORMAL)
                        return
                    if outcome.kind == "call_limit":
                        await _farewell_and_close(ws, tts, recording, cfg)
                        return
                    if outcome.kind == "barged":
                        pending = outcome.barged_transcript
                        if outcome.barged_transcript is not None:
                            turn_latency = VoiceTurnLatency()
                        break
                    if _call_expired(call_deadline):
                        await _farewell_and_close(ws, tts, recording, cfg)
                        return
                    break
            except BotCoreError as exc:
                await _fail_bot(ws, exc)
                return
    finally:
        await _persist_recording(bot, session, conversation_id, recording)
        pump.cancel()
        with suppress(asyncio.CancelledError):
            await pump


async def _apply_overrides(
    start: StartMessage,
    voice: ProfileVoice,
    session: CallerSession,
    bot: BotCoreClient,
    catalog: VoiceCatalog,
) -> ProfileVoice:
    """Głos i tempo wybrane na tę rozmowę; ID głosu sprawdzamy przed utworzeniem rozmowy."""
    sent = start.model_fields_set & {"elevenlabs_voice_id", "speech_rate"}
    if not sent:
        return voice
    profile = voice
    if any(getattr(start, name) in (None, "") for name in sent):
        rows = await bot.profile_voices(session.cookie)
        profile = next((p for p in rows if p.profile_id == voice.profile_id), voice)
    if "elevenlabs_voice_id" in sent:
        chosen = (start.elevenlabs_voice_id or "").strip()
        if chosen:
            try:
                await catalog.check(chosen, session.cookie)
            except VoiceCheckError as exc:
                # Awaria lub limit weryfikacji nie blokuje rozmowy; błędne ID zgłosi wtedy TTS.
                if exc.code not in ("voice_check_unavailable", "voice_check_limit"):
                    raise
        voice = replace(voice, elevenlabs_voice_id=chosen or profile.elevenlabs_voice_id)
    if "speech_rate" in sent:
        rate = start.speech_rate if start.speech_rate is not None else profile.speech_rate
        voice = replace(voice, speech_rate=rate)
    return voice


async def _collect_utterance(
    ws: WebSocket,
    hub: InboundHub,
    cfg: Settings,
    stt: SttEngine,
    speech_stack: AsyncExitStack,
    utterances: int,
    turn_latency: VoiceTurnLatency,
    recording: SessionRecording,
    first_frame: dict[str, Any] | None = None,
    *,
    deadline: float | None = None,
) -> Transcript | None:
    vad = (
        VadState(cfg.vad_silence_ms, cfg.vad_energy_threshold)
        if cfg.utterance_end == "vad"
        else None
    )
    stream: SttStream | None = None
    audio_size = 0
    stt_started: float | None = None

    async def open_stream() -> SttStream:
        nonlocal stream
        if stream is None:
            stream = await speech_stack.enter_async_context(stt.open())
        return stream

    preroll: deque[bytes] = deque()
    preroll_size = 0

    async def send_to_stt(chunk: bytes) -> None:
        nonlocal audio_size, stt_started
        if stt_started is None:
            stt_started = time.perf_counter()
        audio_size += len(chunk)
        await (await open_stream()).send(chunk)

    async def flush_preroll() -> None:
        nonlocal preroll_size
        while preroll:
            await send_to_stt(preroll.popleft())
        preroll_size = 0

    async def finish_stt() -> Transcript:
        nonlocal stt_started
        transcript = await (await open_stream()).finish()
        if stt_started is not None:
            turn_latency.stt_ms = max(0, int((time.perf_counter() - stt_started) * 1000))
        return transcript

    async def feed(chunk: bytes) -> bool:
        """Zwraca True, gdy wypowiedź się skończyła (cisza po mowie albo limit STT)."""
        nonlocal preroll_size
        if len(chunk) > cfg.max_frame_bytes or audio_size + len(chunk) > cfg.max_utterance_bytes:
            await _fail(ws, "audio_too_large", CLOSE_TOO_BIG)
            hub.disconnected = True
            return False
        if utterances >= cfg.max_utterances_per_session:
            await _fail(ws, "session_limit", CLOSE_POLICY)
            hub.disconnected = True
            return False
        if not chunk:
            return False
        recording.append(chunk, max_bytes=cfg.max_recording_bytes)
        ended = bool(vad and vad.feed(chunk))
        if vad and stream is None and not ended and not vad.speech_seen:
            # Cisza przed mową (także czas odtwarzania odpowiedzi) nie liczy się do wypowiedzi.
            preroll.append(chunk)
            preroll_size += len(chunk)
            while preroll_size > PREROLL_BYTES:
                preroll_size -= len(preroll.popleft())
            return False
        await flush_preroll()
        if audio_size + len(chunk) > STT_MAX_AUDIO_BYTES:
            # Szum powyżej progu albo bardzo długa wypowiedź: oddaj to, co jest.
            return True
        await send_to_stt(chunk)
        return ended

    pending = first_frame
    while not hub.disconnected:
        if deadline is not None and _call_expired(deadline) and stream is None and pending is None:
            # Brak trwającej wypowiedzi — oddaj None; pętla _serve zrobi pożegnanie.
            return None
        if pending is not None:
            message = pending
            pending = None
        elif deadline is None:
            message = await hub.get()
        else:
            remaining = deadline - time.monotonic()
            if remaining <= 0 and stream is None:
                return None
            try:
                message = await asyncio.wait_for(
                    hub.get(), timeout=max(remaining, 0.05) if remaining > 0 else 0.05
                )
            except TimeoutError:
                if stream is None:
                    return None
                # Limit minął w trakcie wypowiedzi: domknij STT (dokończ), nie ucinaj PCM w środku.
                if audio_size > 0:
                    return await finish_stt()
                return None
        if message.get("type") == "websocket.disconnect":
            return None
        if (chunk := message.get("bytes")) is not None:
            if await feed(chunk):
                return await finish_stt()
            continue
        kind = text_kind(message)
        if kind == "end":
            return None
        if kind == "end_of_speech":
            if utterances + 1 > cfg.max_utterances_per_session:
                await _fail(ws, "session_limit", CLOSE_POLICY)
                hub.disconnected = True
                return None
            await flush_preroll()
            transcript = await finish_stt() if stream is not None else Transcript("")
            await speech_stack.aclose()
            return transcript
        if kind is not None:
            await ws.send_json({"type": "error", "code": "unknown_message"})
    return None


async def _run_turn(
    ws: WebSocket,
    hub: InboundHub,
    cfg: Settings,
    bot: BotCoreClient,
    tts: TtsEngine,
    stt: SttEngine,
    speech_stack: AsyncExitStack,
    session: CallerSession,
    conversation_id: str,
    text: str,
    confidence: float | None,
    utterances: int,
    turn_latency: VoiceTurnLatency,
    recording: SessionRecording,
    *,
    deadline: float | None = None,
) -> _TurnOutcome:
    # Start TTS pierwszego zdania odpowiedzi; None poza nim (wypełniacz się nie liczy).
    first_audio_from: float | None = None

    def capture_outbound(chunk: bytes) -> None:
        nonlocal first_audio_from
        if first_audio_from is not None:
            turn_latency.tts_first_audio_ms = int((time.perf_counter() - first_audio_from) * 1000)
            first_audio_from = None
        recording.append(chunk, max_bytes=cfg.max_recording_bytes)

    async def report_tts_latency() -> None:
        latency = {k: v for k, v in turn_latency.for_client().items() if k.startswith("tts_")}
        if latency:
            await bot.put_turn_latency(session, conversation_id, request_id, latency)

    unspoken: list[str] = []
    spoke_any = False
    # Nowy request_id na turę: ten sam trafia do bot-core i dalej do Raggera.
    request_id = logbuffer.new_request_id()
    logbuffer.bind(request_id=request_id)
    log.info("voice turn started", extra={"stage": "turn"})
    turn_started = time.perf_counter()
    async for event in bot.turn(
        session,
        conversation_id,
        text,
        confidence,
        client_latency_ms=turn_latency.for_client() or None,
    ):
        if event.kind in ("sentence", "filler"):
            # Po limicie dokańczamy bieżącą odpowiedź; ucinamy dopiero po grace.
            if spoke_any and deadline is not None and _grace_over(deadline, cfg.call_grace_s):
                return _TurnOutcome("call_limit")
            line = str(event.data.get("text", ""))
            tts_started = time.perf_counter()
            first_audio_from = None
            if event.kind == "sentence" and turn_latency.tts_first_sentence_ms is None:
                turn_latency.tts_first_sentence_ms = int((tts_started - turn_started) * 1000)
                first_audio_from = tts_started
            spoken, trigger = await speak_with_barge(
                ws,
                tts,
                event.kind,
                line,
                hub,
                min_barge_bytes=cfg.barge_min_bytes,
                energy_threshold=cfg.vad_energy_threshold if cfg.utterance_end == "vad" else None,
                on_audio=capture_outbound,
                # Wypełniacz to nie treść: szum/echo nie może anulować trwającej odpowiedzi.
                interruptible=event.kind != "filler",
            )
            turn_latency.add_tts(int((time.perf_counter() - tts_started) * 1000))
            spoke_any = True
            if spoken == "barged":
                unspoken.append(line)
                await bot.interrupt(session, conversation_id, unspoken)
                await ws.send_json({"type": "barge_in"})
                await report_tts_latency()
                if deadline is not None and _call_expired(deadline):
                    return _TurnOutcome("call_limit")
                barge_latency = VoiceTurnLatency()
                transcript = await _collect_utterance(
                    ws,
                    hub,
                    cfg,
                    stt,
                    speech_stack,
                    utterances,
                    barge_latency,
                    recording,
                    first_frame=trigger,
                    deadline=deadline,
                )
                return _TurnOutcome("barged", barged_transcript=transcript)
        elif event.kind == "final":
            merged = dict(event.data.get("latency_ms") or {})
            merged.update(turn_latency.for_client())
            payload = {k: event.data.get(k) for k in FINAL_FIELDS if k != "latency_ms"}
            if merged:
                payload["latency_ms"] = merged
            log.info(
                "voice turn latency",
                extra={
                    "latency_ms": {
                        "conversation_id": conversation_id,
                        **merged,
                    }
                },
            )
            await ws.send_json({"type": "final", **payload})
            await report_tts_latency()
            end = bool(event.data.get("end_conversation"))
            return _TurnOutcome("end_conversation" if end else "done")
    raise BotCoreError(None)


async def _farewell_and_close(
    ws: WebSocket,
    tts: TtsEngine,
    recording: SessionRecording,
    cfg: Settings,
) -> None:
    log.info("voice call time limit reached max_call_s=%s", cfg.max_call_s)
    await _speak_blocking(ws, tts, "sentence", CALL_LIMIT_GOODBYE, recording, cfg)
    await ws.send_json(
        {
            "type": "final",
            "intent": "call_limit",
            "route": "meta",
            "end_conversation": True,
            "escalation_reason": None,
        }
    )
    await ws.close(code=CLOSE_NORMAL)


async def _speak_blocking(
    ws: WebSocket,
    tts: TtsEngine,
    kind: str,
    text: str,
    recording: SessionRecording,
    cfg: Settings,
) -> None:
    if not text:
        return
    await ws.send_json({"type": kind, "text": text})
    async with aclosing(tts.synthesize(text)) as raw:
        async for frame in iter_pcm16_frames(raw):
            recording.append(frame, max_bytes=cfg.max_recording_bytes)
            await ws.send_bytes(frame)


async def _persist_recording(
    bot: BotCoreClient,
    session: CallerSession,
    conversation_id: str,
    recording: SessionRecording,
) -> None:
    if recording.empty:
        return
    if recording.truncated:
        log.warning(
            "session recording truncated before upload",
            extra={"conversation_id": conversation_id},
        )
    await bot.put_recording(session, conversation_id, recording.body())


async def _read_start(ws: WebSocket) -> StartMessage | None:
    message = await ws.receive()
    if message["type"] == "websocket.disconnect":
        raise WebSocketDisconnect
    try:
        start = StartMessage.model_validate_json(message.get("text") or "")
    except ValidationError:
        return None
    return start if start.type == "start" else None


async def _fail(ws: WebSocket, code: str, close_code: int) -> None:
    await ws.send_json({"type": "error", "code": code})
    await ws.close(code=close_code)


async def _fail_bot(ws: WebSocket, exc: BotCoreError) -> None:
    log.warning("bot-core error status=%s", exc.status)
    if exc.status in (401, 403):
        await _fail(ws, "unauthenticated", CLOSE_POLICY)
    elif exc.status in (404, 409):
        await _fail(ws, "conversation_unavailable", CLOSE_POLICY)
    else:
        await _fail(ws, "bot_core_unavailable", CLOSE_INTERNAL)
