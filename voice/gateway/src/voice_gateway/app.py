"""WebSocket audio gateway (VA-02). Protokół: `docs/voice-gateway.md`."""

import json
import logging
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, aclosing, asynccontextmanager, suppress
from typing import Any

import httpx
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field, ValidationError

from voice_gateway.bot_client import BotCoreClient, BotCoreError, CallerSession
from voice_gateway.config import Settings
from voice_gateway.speech import SpeechError, SttEngine, TtsEngine, build_stt, build_tts

log = logging.getLogger("voice_gateway")

CLOSE_NORMAL = 1000
CLOSE_POLICY = 1008
CLOSE_TOO_BIG = 1009
CLOSE_INTERNAL = 1011

FINAL_FIELDS = ("intent", "route", "end_conversation", "escalation_reason")


class _NoTransportDebug(logging.Filter):
    """Uvicorn/websockets DEBUG i ASGI TRACE ujawniają audio, tekst i cookie."""

    def filter(self, record: logging.LogRecord) -> bool:
        return record.levelno >= logging.INFO


class StartMessage(BaseModel):
    type: str
    csrf_token: str = Field(min_length=1, max_length=256)
    persona_id: str | None = Field(default=None, max_length=64)


def create_app(
    settings: Settings | None = None,
    *,
    stt: SttEngine | None = None,
    tts: TtsEngine | None = None,
    http: httpx.AsyncClient | None = None,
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
    stt_engine = stt or build_stt(cfg)
    tts_engine = tts or build_tts(cfg)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        client = http or httpx.AsyncClient(
            base_url=cfg.bot_core_url, timeout=cfg.bot_core_timeout_s
        )
        app.state.bot = BotCoreClient(client)
        try:
            yield
        finally:
            if http is None:
                await client.aclose()

    app = FastAPI(title="SimplyBot voice gateway", lifespan=lifespan)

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
        with suppress(WebSocketDisconnect):
            try:
                async with AsyncExitStack() as speech_stack:
                    await _serve(ws, cfg, app.state.bot, stt_engine, tts_engine, speech_stack)
            except SpeechError:
                log.warning("speech provider unavailable")
                await _fail(ws, "speech_unavailable", CLOSE_INTERNAL)

    return app


async def _serve(
    ws: WebSocket,
    cfg: Settings,
    bot: BotCoreClient,
    stt: SttEngine,
    tts: TtsEngine,
    speech_stack: AsyncExitStack,
) -> None:
    start = await _read_start(ws)
    if start is None:
        await _fail(ws, "invalid_start", CLOSE_POLICY)
        return
    session = CallerSession(cookie=ws.headers["cookie"], csrf_token=start.csrf_token)
    try:
        created = await bot.create_conversation(session, start.persona_id)
    except BotCoreError as exc:
        await _fail_bot(ws, exc)
        return
    await ws.send_json({"type": "ready", "conversation_id": created.conversation_id})
    await _speak(ws, tts, "sentence", created.greeting)

    stream = None
    audio_size = 0
    utterances = 0
    while True:
        message = await ws.receive()
        if message["type"] == "websocket.disconnect":
            return
        if (chunk := message.get("bytes")) is not None:
            audio_size += len(chunk)
            if len(chunk) > cfg.max_frame_bytes or audio_size > cfg.max_utterance_bytes:
                await _fail(ws, "audio_too_large", CLOSE_TOO_BIG)
                return
            if utterances >= cfg.max_utterances_per_session:
                await _fail(ws, "session_limit", CLOSE_POLICY)
                return
            if chunk:
                if stream is None:
                    stream = await speech_stack.enter_async_context(stt.open())
                await stream.send(chunk)
            continue
        kind = _text_type(message.get("text"))
        if kind == "end":
            await ws.close(code=CLOSE_NORMAL)
            return
        if kind != "end_of_speech":
            await ws.send_json({"type": "error", "code": "unknown_message"})
            continue
        audio_size = 0
        utterances += 1
        if utterances > cfg.max_utterances_per_session:
            await _fail(ws, "session_limit", CLOSE_POLICY)
            return
        transcript = await stream.finish() if stream is not None else None
        await speech_stack.aclose()
        stream = None
        if transcript is None or not transcript.text:
            await ws.send_json({"type": "error", "code": "empty_utterance"})
            continue
        await ws.send_json(
            {"type": "transcript", "text": transcript.text, "confidence": transcript.confidence}
        )
        try:
            if await _run_turn(
                ws,
                bot,
                tts,
                session,
                created.conversation_id,
                transcript.text,
                transcript.confidence,
            ):
                await ws.close(code=CLOSE_NORMAL)
                return
        except BotCoreError as exc:
            await _fail_bot(ws, exc)
            return


async def _run_turn(
    ws: WebSocket,
    bot: BotCoreClient,
    tts: TtsEngine,
    session: CallerSession,
    conversation_id: str,
    text: str,
    confidence: float | None,
) -> bool:
    """Zwraca True, gdy bot-core zakończył rozmowę (`end_conversation`)."""
    async for event in bot.turn(session, conversation_id, text, confidence):
        if event.kind in ("sentence", "filler"):
            await _speak(ws, tts, event.kind, str(event.data.get("text", "")))
        elif event.kind == "final":
            await ws.send_json({"type": "final", **{k: event.data.get(k) for k in FINAL_FIELDS}})
            return bool(event.data.get("end_conversation"))
    # Strumień bez `final` = zerwana tura; nie udajemy sukcesu.
    raise BotCoreError(None)


async def _speak(ws: WebSocket, tts: TtsEngine, kind: str, text: str) -> None:
    if not text:
        return
    await ws.send_json({"type": kind, "text": text})
    async with aclosing(tts.synthesize(text)) as audio:
        async for chunk in audio:
            await ws.send_bytes(chunk)


async def _read_start(ws: WebSocket) -> StartMessage | None:
    message = await ws.receive()
    if message["type"] == "websocket.disconnect":
        raise WebSocketDisconnect
    try:
        start = StartMessage.model_validate_json(message.get("text") or "")
    except ValidationError:
        return None
    return start if start.type == "start" else None


def _text_type(raw: str | None) -> str | None:
    try:
        data: Any = json.loads(raw or "")
    except json.JSONDecodeError:
        return None
    return data.get("type") if isinstance(data, dict) else None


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
