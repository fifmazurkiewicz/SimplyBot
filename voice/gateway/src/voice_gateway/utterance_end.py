"""Wykrywanie końca wypowiedzi: jawny `end_of_speech` lub prosty VAD PCM (VA-05)."""

from __future__ import annotations

import struct
from dataclasses import dataclass


@dataclass
class VadState:
    """PCM 16 kHz mono s16le — progi energii, bez zewnętrznych bibliotek."""

    silence_ms: int
    threshold: int
    _speech_seen: bool = False
    _silence_samples: int = 0
    _frame_ms: int = 20

    def feed(self, chunk: bytes) -> bool:
        """Zwraca True, gdy po mowie nastąpiła cisza dłuższa niż `silence_ms`."""
        if len(chunk) < 2 or len(chunk) % 2:
            return False
        samples = struct.unpack(f"<{len(chunk) // 2}h", chunk)
        frame_samples = max(1, self._frame_ms * 16)  # 16 kHz
        need_samples = self.silence_ms * 16
        for offset in range(0, len(samples), frame_samples):
            frame = samples[offset : offset + frame_samples]
            if not frame:
                continue
            energy = sum(abs(s) for s in frame) // len(frame)
            if energy >= self.threshold:
                self._speech_seen = True
                self._silence_samples = 0
                continue
            if not self._speech_seen:
                continue
            self._silence_samples += len(frame)
            if self._silence_samples >= need_samples:
                self.reset()
                return True
        return False

    @property
    def speech_seen(self) -> bool:
        return self._speech_seen

    def reset(self) -> None:
        self._speech_seen = False
        self._silence_samples = 0
