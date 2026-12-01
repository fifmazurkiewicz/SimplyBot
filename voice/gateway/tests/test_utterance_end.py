"""Prosty VAD PCM pod VA-05."""

import struct

from voice_gateway.utterance_end import VadState


def _pcm(samples: list[int]) -> bytes:
    return struct.pack(f"<{len(samples)}h", *samples)


def test_vad_detects_silence_after_speech() -> None:
    vad = VadState(silence_ms=40, threshold=500)
    speech = _pcm([2000, 1800, 2200, 1900] * 20)
    silence_frame = _pcm([0, 5] * 160)  # ~20 ms przy 16 kHz
    assert not vad.feed(speech)
    assert not vad.feed(silence_frame)
    assert vad.feed(silence_frame)
