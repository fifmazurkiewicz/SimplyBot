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
    _silence_frames: int = 0
    _frame_ms: int = 20

    def feed(self, chunk: bytes) -> bool:
        """Zwraca True, gdy po mowie nastąpiła cisza dłuższa niż `silence_ms`."""
        if len(chunk) < 2 or len(chunk) % 2:
            return False
        samples = struct.unpack(f"<{len(chunk) // 2}h", chunk)
        frame_samples = max(1, self._frame_ms * 16)  # 16 kHz
        need_frames = max(1, self.silence_ms // self._frame_ms)
        for offset in range(0, len(samples), frame_samples):
            frame = samples[offset : offset + frame_samples]
            if not frame:
                continue
            energy = sum(abs(s) for s in frame) // len(frame)
            if energy >= self.threshold:
                self._speech_seen = True
                self._silence_frames = 0
                continue
            if not self._speech_seen:
                continue
            self._silence_frames += 1
            if self._silence_frames >= need_frames:
                self.reset()
                return True
        return False

    def reset(self) -> None:
        self._speech_seen = False
        self._silence_frames = 0
