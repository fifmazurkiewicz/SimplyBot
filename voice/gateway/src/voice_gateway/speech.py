"""Streaming ElevenLabs PL. Nigdy nie loguj treści ani wyjątków transportu (ADR 0001)."""

import asyncio
import base64
import json
import logging
import re
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import AbstractAsyncContextManager, aclosing, asynccontextmanager, suppress
from dataclasses import dataclass
from typing import Protocol

import httpx
from websockets.asyncio.client import ClientConnection, connect

from voice_gateway.config import Settings

log = logging.getLogger("voice_gateway.speech")


# Jedna wypowiedź w STT: 30 s PCM16 16 kHz mono.
STT_MAX_AUDIO_BYTES = 30 * 16000 * 2


class SpeechError(Exception):
    """Awaria dostawcy mowy. `reason` to wyłącznie techniczny slug (klasa wyjątku, kod HTTP/WS)."""

    def __init__(self, reason: str = "unspecified") -> None:
        super().__init__("speech_unavailable")
        self.reason = reason


async def _provider_code(response: httpx.Response) -> str:
    """Maszynowy kod błędu ElevenLabs (`detail.status`, np. quota_exceeded); inne pola pomijamy."""
    try:
        detail = json.loads(await response.aread()).get("detail")
        code = detail.get("status") if isinstance(detail, dict) else None
    except Exception:
        return ""
    return f":{code}" if isinstance(code, str) and re.fullmatch(r"[a-z_]{1,40}", code) else ""


def _reason(stage: str, exc: BaseException) -> str:
    """Slug przyczyny bez treści: etap, klasa wyjątku i ewentualny kod statusu/zamknięcia."""
    code = getattr(getattr(exc, "response", None), "status_code", None)
    if code is None:
        code = getattr(getattr(exc, "rcvd", None), "code", None)
    return f"{stage}:{type(exc).__name__}" + (f":{code}" if code is not None else "")


@dataclass(frozen=True)
class Transcript:
    text: str
    confidence: float | None = None


class SttStream(Protocol):
    async def send(self, audio: bytes) -> None: ...
    async def finish(self) -> Transcript: ...


class SttEngine(Protocol):
    def open(self) -> AbstractAsyncContextManager[SttStream]: ...


class TtsEngine(Protocol):
    def synthesize(self, text: str) -> AsyncGenerator[bytes]: ...


class StubStt:
    @asynccontextmanager
    async def open(self) -> AsyncIterator[SttStream]:
        yield _StubStream()


# Stub nie rozpoznaje mowy: surowe PCM z mikrofonu (D-95) dostaje tę wypowiedź demonstracyjną.
STUB_PCM_TRANSCRIPT = "Ile kosztuje wypłata z bankomatu za granicą?"


class _StubStream:
    def __init__(self) -> None:
        self.audio = bytearray()

    async def send(self, audio: bytes) -> None:
        self.audio.extend(audio)

    async def finish(self) -> Transcript:
        try:
            text = bytes(self.audio).decode("utf-8").strip()
        except UnicodeDecodeError:
            text = ""
        # Tryb dev/testy: bajty to tekst UTF-8. Prawdziwe PCM (bajty sterujące) → fraza demo.
        if not text or not text.isprintable():
            text = STUB_PCM_TRANSCRIPT
        return Transcript(text, 1.0)


class StubTts:
    async def synthesize(self, text: str) -> AsyncGenerator[bytes]:
        yield text.encode("utf-8")


class _ElevenLabsStream:
    def __init__(self, socket: ClientConnection, timeout: float) -> None:
        self.socket = socket
        self.timeout = timeout
        self.audio_bytes = 0
        # Czytaj równolegle z wysyłaniem: partiale nie mogą zatkać bufora WS.
        self.result = asyncio.create_task(self._receive())

    async def _receive(self) -> Transcript:
        while True:
            event = json.loads(await self.socket.recv())
            if not isinstance(event, dict):
                raise SpeechError("stt_bad_event")
            kind = event.get("message_type")
            if kind == "committed_transcript":
                text = event.get("text")
                if not isinstance(text, str):
                    raise SpeechError("stt_bad_event")
                return Transcript(text.strip())
            if kind not in ("session_started", "partial_transcript", "warning"):
                # `error`-type zdarzenia ElevenLabs: tylko nazwa typu, nigdy treść.
                raise SpeechError(f"stt_event:{kind if isinstance(kind, str) else 'unknown'}"[:80])

    async def send(self, audio: bytes) -> None:
        try:
            self.audio_bytes += len(audio)
            # Manual STT sam commituje po ~36 s. Minimalny provider obsługuje
            # jedną wypowiedź do 30 s; dłuższe odrzuca, zamiast ucinać transkrypt.
            if self.audio_bytes > STT_MAX_AUDIO_BYTES:
                raise SpeechError("stt_too_long")
            if len(audio) % 2:
                raise SpeechError("pcm_odd_bytes")  # PCM16: pełne próbki, bez nagłówka WAV.
            if self.result.done():
                self.result.result()
                raise SpeechError("stt_closed_early")
            async with asyncio.timeout(self.timeout):
                await self.socket.send(
                    json.dumps(
                        {
                            "message_type": "input_audio_chunk",
                            "audio_base_64": base64.b64encode(audio).decode("ascii"),
                            "sample_rate": 16000,
                        }
                    )
                )
        except SpeechError:
            raise
        except Exception as exc:
            raise SpeechError(_reason("stt_send", exc)) from None

    async def finish(self) -> Transcript:
        try:
            async with asyncio.timeout(self.timeout):
                await self.socket.send(
                    json.dumps(
                        {
                            "message_type": "input_audio_chunk",
                            "audio_base_64": "",
                            "commit": True,
                            "sample_rate": 16000,
                        }
                    )
                )
                return await self.result
        except SpeechError:
            raise
        except Exception as exc:
            raise SpeechError(_reason("stt_finish", exc)) from None

    async def close(self) -> None:
        self.result.cancel()
        with suppress(asyncio.CancelledError, Exception):
            await self.result


class ElevenLabsStt:
    def __init__(self, key: str, timeout: float) -> None:
        self.key = key
        self.timeout = timeout

    @asynccontextmanager
    async def open(self) -> AsyncIterator[SttStream]:
        # Osobny logger transportu: DEBUG websockets zawiera nagłówki i audio.
        quiet = logging.Logger("voice_gateway.private_stt_transport", level=logging.CRITICAL + 1)
        try:
            socket = await connect(
                "wss://api.elevenlabs.io/v1/speech-to-text/realtime"
                "?model_id=scribe_v2_realtime&language_code=pl"
                "&audio_format=pcm_16000&commit_strategy=manual",
                additional_headers={"xi-api-key": self.key},
                open_timeout=self.timeout,
                close_timeout=1,
                max_size=1024 * 1024,
                logger=quiet,
            )
        except Exception as exc:
            raise SpeechError(_reason("stt_connect", exc)) from None
        stream = _ElevenLabsStream(socket, self.timeout)
        try:
            yield stream
        finally:
            await stream.close()
            with suppress(Exception):
                await socket.close()


class ElevenLabsTts:
    def __init__(
        self,
        key: str,
        voice: str,
        timeout: float,
        *,
        speech_rate: float = 1.0,
        http: httpx.AsyncClient | None = None,
    ) -> None:
        self.key = key
        self.voice = voice
        self.timeout = timeout
        self.speech_rate = speech_rate
        self.http = http

    async def synthesize(self, text: str) -> AsyncGenerator[bytes]:
        try:
            # Budżet obejmuje cały strumień, także serwer powoli dosyłający audio.
            async with asyncio.timeout(self.timeout):
                if self.http is not None:
                    async with aclosing(self._stream(self.http, text)) as audio:
                        async for chunk in audio:
                            yield chunk
                else:
                    async with (
                        httpx.AsyncClient(timeout=self.timeout) as http,
                        aclosing(self._stream(http, text)) as audio,
                    ):
                        async for chunk in audio:
                            yield chunk
        except SpeechError:
            raise
        except Exception as exc:
            raise SpeechError(_reason("tts_stream", exc)) from None

    async def _stream(self, http: httpx.AsyncClient, text: str) -> AsyncGenerator[bytes]:
        async with http.stream(
            "POST",
            f"https://api.elevenlabs.io/v1/text-to-speech/{self.voice}/stream",
            params={"output_format": "pcm_24000"},
            headers={"xi-api-key": self.key},
            json={
                "text": text,
                "model_id": "eleven_flash_v2_5",
                "language_code": "pl",
                "voice_settings": {"speed": self.speech_rate},
            },
        ) as response:
            if response.status_code != 200:
                raise SpeechError(
                    f"tts_http:{response.status_code}{await _provider_code(response)}"
                )
            size = 0
            async for chunk in response.aiter_bytes():
                size += len(chunk)
                if size > 8 * 1024 * 1024:
                    raise SpeechError("tts_too_large")
                if chunk:
                    yield chunk
            if not size:
                raise SpeechError("tts_empty")


def build_stt(cfg: Settings) -> SttEngine:
    if cfg.stt_backend == "stub":
        return StubStt()
    if cfg.stt_backend != "elevenlabs":
        raise ValueError("unsupported STT backend")
    key = cfg.elevenlabs_api_key.get_secret_value().strip()
    if not key:
        log.warning("STT credentials missing; using stub")
        return StubStt()
    return ElevenLabsStt(key, cfg.speech_timeout_s)


def build_tts(
    cfg: Settings,
    *,
    elevenlabs_voice_id: str | None = None,
    speech_rate: float | None = None,
    http: httpx.AsyncClient | None = None,
) -> TtsEngine:
    if cfg.tts_backend == "stub":
        return StubTts()
    if cfg.tts_backend != "elevenlabs":
        raise ValueError("unsupported TTS backend")
    key = cfg.elevenlabs_api_key.get_secret_value().strip()
    voice = (elevenlabs_voice_id or cfg.elevenlabs_voice_id).strip()
    rate = speech_rate if speech_rate is not None else 1.0
    if not key or not voice:
        log.warning("TTS credentials or voice missing; using stub")
        return StubTts()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", voice):
        raise ValueError("invalid ElevenLabs voice ID")
    if not 0.5 <= rate <= 2.0:
        raise ValueError("invalid speech rate")
    return ElevenLabsTts(key, voice, cfg.speech_timeout_s, speech_rate=rate, http=http)
