"""Kolejka ramek WS i odtwarzanie TTS z barge-in (VA-05)."""

from __future__ import annotations

import asyncio
import struct
from collections.abc import Callable
from contextlib import aclosing, suppress
from dataclasses import dataclass, field
from typing import Any, Literal

from fastapi import WebSocket

from voice_gateway.pcm_frames import Pcm16FramePacker
from voice_gateway.speech import TtsEngine

_BARGE_MIN_BYTES = 1


@dataclass
class InboundHub:
    """Jedno `receive()` na gniazdo; reszta sesji czyta z kolejki."""

    queue: asyncio.Queue[dict[str, Any]] = field(default_factory=asyncio.Queue)
    disconnected: bool = False

    def put_nowait(self, message: dict[str, Any]) -> None:
        self.queue.put_nowait(message)
        if message.get("type") == "websocket.disconnect":
            self.disconnected = True

    def drop_audio(self) -> None:
        """Odrzuca zakolejkowane ramki audio; komunikaty tekstowe (end/disconnect) zostają."""
        kept = []
        while not self.queue.empty():
            message = self.queue.get_nowait()
            if message.get("bytes") is None:
                kept.append(message)
        for message in kept:
            self.queue.put_nowait(message)

    async def get(self) -> dict[str, Any]:
        return await self.queue.get()


async def pump_inbound(ws: WebSocket, hub: InboundHub) -> None:
    while not hub.disconnected:
        message = await ws.receive()
        hub.put_nowait(dict(message))
        if hub.disconnected:
            return


def text_kind(message: dict[str, Any]) -> str | None:
    import json

    raw = message.get("text")
    try:
        data: Any = json.loads(raw or "")
    except json.JSONDecodeError:
        return None
    return data.get("type") if isinstance(data, dict) else None


def is_barge_frame(
    message: dict[str, Any],
    *,
    min_bytes: int = _BARGE_MIN_BYTES,
    energy_threshold: int | None = None,
) -> bool:
    chunk = message.get("bytes")
    if chunk is None or len(chunk) < min_bytes:
        return False
    if energy_threshold is None:
        return True
    if len(chunk) % 2:
        return False
    samples = struct.iter_unpack("<h", chunk)
    total_energy: int = sum(abs(sample) for (sample,) in samples)
    return total_energy >= energy_threshold * (len(chunk) // 2)


async def _never() -> dict[str, Any]:
    await asyncio.Event().wait()
    raise AssertionError  # pragma: no cover


SpeakOutcome = Literal["finished", "barged"]


async def speak_with_barge(
    ws: WebSocket,
    tts: TtsEngine,
    kind: str,
    text: str,
    hub: InboundHub,
    *,
    min_barge_bytes: int,
    energy_threshold: int | None = None,
    on_audio: Callable[[bytes], None] | None = None,
    interruptible: bool = True,
) -> tuple[SpeakOutcome, dict[str, Any] | None]:
    """Wysyła TTS; przy audio użytkownika w trakcie zwraca `barged` i ramkę wyzwalającą."""
    if not text:
        return "finished", None
    await ws.send_json({"type": kind, "text": text})

    async def wait_barge() -> dict[str, Any]:
        while True:
            message = await hub.get()
            if message.get("type") == "websocket.disconnect":
                return message
            if is_barge_frame(
                message, min_bytes=min_barge_bytes, energy_threshold=energy_threshold
            ):
                return message
            if text_kind(message) == "end":
                return message
            # Inne teksty w trakcie odpowiedzi bota — ignorujemy (np. powtórny end_of_speech).
            if text_kind(message) is not None:
                continue

    barge = asyncio.create_task(wait_barge() if interruptible else _never())
    packer = Pcm16FramePacker()
    try:
        async with aclosing(tts.synthesize(text)) as audio:
            stream = audio.__aiter__()
            while True:

                async def _next_chunk() -> bytes:
                    return await stream.__anext__()

                next_chunk: asyncio.Task[bytes] = asyncio.create_task(_next_chunk())
                done, _pending = await asyncio.wait(
                    {next_chunk, barge}, return_when=asyncio.FIRST_COMPLETED
                )
                if barge in done:
                    next_chunk.cancel()
                    with suppress(asyncio.CancelledError, StopAsyncIteration):
                        await next_chunk
                    return "barged", barge.result()
                try:
                    chunk = next_chunk.result()
                except StopAsyncIteration:
                    break
                for frame in packer.push(chunk):
                    await ws.send_bytes(frame)
                    if on_audio is not None:
                        on_audio(frame)
            for frame in packer.flush():
                await ws.send_bytes(frame)
                if on_audio is not None:
                    on_audio(frame)
        if not barge.done():
            barge.cancel()
            with suppress(asyncio.CancelledError):
                await barge
        if not interruptible:
            hub.drop_audio()  # echo/szum z czasu wypełniacza nie jest wypowiedzią
        return "finished", None
    finally:
        if not barge.done():
            barge.cancel()
            with suppress(asyncio.CancelledError):
                await barge
