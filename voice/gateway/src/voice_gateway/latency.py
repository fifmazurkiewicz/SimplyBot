"""Pomiar latencji STT/TTS w gateway (VA-07)."""

from __future__ import annotations

import time
from dataclasses import dataclass


def _ms(start: float) -> int:
    return max(0, int((time.perf_counter() - start) * 1000))


@dataclass
class VoiceTurnLatency:
    stt_ms: int | None = None
    tts_ms: int = 0
    tts_measured: bool = False
    # Od wysłania tury do bot-core do przekazania pierwszego zdania odpowiedzi do TTS.
    tts_first_sentence_ms: int | None = None
    # Od przekazania tego zdania do TTS do pierwszej ramki audio (time to first audio).
    tts_first_audio_ms: int | None = None

    def add_tts(self, ms: int) -> None:
        self.tts_measured = True
        self.tts_ms += max(0, ms)

    def for_client(self) -> dict[str, int]:
        out: dict[str, int] = {}
        if self.stt_ms is not None:
            out["stt_ms"] = self.stt_ms
        if self.tts_measured:
            out["tts_ms"] = self.tts_ms
        if self.tts_first_sentence_ms is not None:
            out["tts_first_sentence_ms"] = self.tts_first_sentence_ms
        if self.tts_first_audio_ms is not None:
            out["tts_first_audio_ms"] = self.tts_first_audio_ms
        return out

    def log_extra(self, conversation_id: str) -> dict[str, object]:
        return {
            "latency_ms": {
                "conversation_id": conversation_id,
                **self.for_client(),
            }
        }
