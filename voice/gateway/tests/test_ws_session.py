"""Testy barge-in bez wiszącego TestClient (VA-05)."""

import asyncio
from collections.abc import AsyncGenerator
from typing import Any, cast

from fastapi import WebSocket
from voice_gateway.pcm_frames import TTS_FRAME_BYTES
from voice_gateway.speech import TtsEngine
from voice_gateway.ws_session import InboundHub, speak_with_barge


class _Sink:
    def __init__(self) -> None:
        self.json: list[dict[str, Any]] = []
        self.bytes: list[bytes] = []

    async def send_json(self, payload: dict[str, Any]) -> None:
        self.json.append(payload)

    async def send_bytes(self, chunk: bytes) -> None:
        self.bytes.append(chunk)


class _HoldTts:
    def __init__(self) -> None:
        self.blocked = asyncio.Event()

    async def synthesize(self, text: str) -> AsyncGenerator[bytes]:
        # Pełna ramka 100 ms, potem blokada — barge nie dostanie drugiego kawałka.
        yield b"\x01\x00" * (TTS_FRAME_BYTES // 2)
        await self.blocked.wait()
        yield text.encode()


def test_speak_with_barge_stops_before_second_chunk() -> None:
    """VA-05 / D-96: barge-in nadal przerywa TTS przy napływie audio użytkownika."""
    asyncio.run(_test_speak_with_barge_stops_before_second_chunk())


async def _test_speak_with_barge_stops_before_second_chunk() -> None:
    hub = InboundHub()
    sink = _Sink()
    tts = _HoldTts()

    async def pump_barge() -> None:
        hub.put_nowait({"bytes": bytes(640), "type": "websocket.receive"})
        await asyncio.sleep(0.02)
        hub.put_nowait({"bytes": b"user", "type": "websocket.receive"})

    pump = asyncio.create_task(pump_barge())
    spoken, trigger = await speak_with_barge(
        cast(WebSocket, sink),
        cast(TtsEngine, tts),
        "sentence",
        "Długie zdanie",
        hub,
        min_barge_bytes=1,
        energy_threshold=400,
    )
    await pump
    assert spoken == "barged"
    assert trigger is not None and trigger.get("bytes") == b"user"
    assert sink.json == [{"type": "sentence", "text": "Długie zdanie"}]
    assert sink.bytes == [b"\x01\x00" * (TTS_FRAME_BYTES // 2)]


def test_speak_with_barge_tags_outbound_filler_kind() -> None:
    asyncio.run(_test_speak_with_barge_tags_outbound_filler_kind())


async def _test_speak_with_barge_tags_outbound_filler_kind() -> None:
    hub = InboundHub()
    sink = _Sink()
    filler = "Chwileczkę, sprawdzam."

    class _OnceTts:
        async def synthesize(self, text: str) -> AsyncGenerator[bytes]:
            assert text == filler
            yield text.encode()

    spoken, trigger = await speak_with_barge(
        cast(WebSocket, sink),
        cast(TtsEngine, _OnceTts()),
        "filler",
        filler,
        hub,
        min_barge_bytes=1,
    )
    assert spoken == "finished"
    assert trigger is None
    assert sink.json == [{"type": "filler", "text": filler}]
    raw = filler.encode()
    assert sink.bytes == [raw[: len(raw) - len(raw) % 2]]


def test_stub_stt_gives_a_demo_utterance_for_real_pcm_and_keeps_text_bytes() -> None:
    """Stub z prawdziwym mikrofonem (PCM, D-95) nie może wysyłać do bot-core śmieci (422)."""
    from voice_gateway.speech import STUB_PCM_TRANSCRIPT, StubStt

    async def transcribe(audio: bytes) -> str:
        async with StubStt().open() as stream:
            await stream.send(audio)
            return (await stream.finish()).text

    pcm = bytes([0, 0, 53, 6, 43, 12, 255, 17, 106, 22])  # bajty sterujące/nie-UTF-8
    assert asyncio.run(transcribe(pcm)) == STUB_PCM_TRANSCRIPT
    assert asyncio.run(transcribe(b"Ile kosztuje karta?")) == "Ile kosztuje karta?"


def test_filler_is_not_interrupted_by_noise_and_noise_is_not_kept_as_an_utterance() -> None:
    """Echo/szum podczas wypełniacza nie anuluje odpowiedzi ani nie zostaje wypowiedzią."""
    asyncio.run(_test_filler_not_interrupted())


async def _test_filler_not_interrupted() -> None:
    hub = InboundHub()
    sink = _Sink()
    loud = b"\xff\x7f" * 400
    hub.put_nowait({"bytes": loud, "type": "websocket.receive"})
    hub.put_nowait({"text": '{"type": "end"}', "type": "websocket.receive"})

    class _OnceTts:
        async def synthesize(self, text: str) -> AsyncGenerator[bytes]:
            await asyncio.sleep(0.01)
            yield text.encode()

    spoken, trigger = await speak_with_barge(
        cast(WebSocket, sink),
        cast(TtsEngine, _OnceTts()),
        "filler",
        "Chwileczkę, sprawdzam.",
        hub,
        min_barge_bytes=1,
        energy_threshold=400,
        interruptible=False,
    )
    assert (spoken, trigger) == ("finished", None)
    assert sink.bytes  # wypełniacz wybrzmiał w całości
    left = [hub.queue.get_nowait() for _ in range(hub.queue.qsize())]
    assert [m.get("text") for m in left] == ['{"type": "end"}']  # audio odrzucone, end zostaje
