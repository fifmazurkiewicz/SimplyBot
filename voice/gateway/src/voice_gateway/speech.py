"""Porty STT/TTS (D-24). Stuby działają bez sieci i kluczy ElevenLabs (VA-03/VA-04)."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Transcript:
    text: str
    confidence: float | None = None


class SttEngine(Protocol):
    async def transcribe(self, audio: bytes) -> Transcript: ...


class TtsEngine(Protocol):
    async def synthesize(self, text: str) -> bytes: ...


class StubStt:
    """„Audio” to UTF-8 tekst — pozwala testować pion bez prawdziwego STT."""

    async def transcribe(self, audio: bytes) -> Transcript:
        return Transcript(text=audio.decode("utf-8", errors="replace").strip(), confidence=1.0)


class StubTts:
    """Zwraca zdanie jako UTF-8 zamiast dźwięku."""

    async def synthesize(self, text: str) -> bytes:
        return text.encode("utf-8")


def build_stt(backend: str) -> SttEngine:
    if backend == "stub":
        return StubStt()
    raise ValueError(f"unsupported STT backend: {backend!r} (ElevenLabs: VA-03)")


def build_tts(backend: str) -> TtsEngine:
    if backend == "stub":
        return StubTts()
    raise ValueError(f"unsupported TTS backend: {backend!r} (ElevenLabs: VA-04)")
