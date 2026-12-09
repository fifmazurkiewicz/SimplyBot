"""Behawioralne testy VAD / końca wypowiedzi (VA-05, D-96)."""

import struct

from voice_gateway.config import Settings
from voice_gateway.utterance_end import VadState


def _pcm(samples: list[int]) -> bytes:
    return struct.pack(f"<{len(samples)}h", *samples)


def _silence_ms(ms: int, amplitude: int = 0) -> bytes:
    """Ramka ciszy (lub szumu poniżej progu) o zadanym czasie przy 16 kHz."""
    n = max(1, (16_000 * ms) // 1000)
    return _pcm([amplitude] * n)


def _speech_ms(ms: int, amplitude: int = 2000) -> bytes:
    n = max(1, (16_000 * ms) // 1000)
    return _pcm([amplitude if i % 2 == 0 else -amplitude for i in range(n)])


def test_default_utterance_end_is_vad() -> None:
    assert Settings(_env_file=None).utterance_end == "vad"


def test_vad_ends_utterance_after_configured_silence() -> None:
    """Koniec wypowiedzi po ciszy ≥ silence_ms (użytkownik skończył mówić)."""
    vad = VadState(silence_ms=600, threshold=400)
    assert not vad.feed(_speech_ms(40))
    assert not vad.feed(_silence_ms(500))
    assert vad.feed(_silence_ms(120))


def test_vad_measures_short_browser_frames_in_samples() -> None:
    vad = VadState(silence_ms=100, threshold=400)
    assert not vad.feed(_speech_ms(20))
    for _ in range(49):
        assert not vad.feed(_silence_ms(2))
    assert vad.feed(_silence_ms(2))


def test_vad_ignores_short_pause_inside_speech() -> None:
    """Krótka pauza (< silence_ms) nie kończy wypowiedzi — brak fałszywego końca."""
    vad = VadState(silence_ms=600, threshold=400)
    assert not vad.feed(_speech_ms(40))
    assert not vad.feed(_silence_ms(200))
    assert not vad.feed(_speech_ms(40))
    assert not vad.feed(_silence_ms(200))


def test_vad_requires_speech_before_silence() -> None:
    """Cisza na starcie (bez mowy) nie uruchamia końca wypowiedzi."""
    vad = VadState(silence_ms=40, threshold=500)
    silence = _pcm([0, 5] * 160)
    assert not vad.feed(silence)
    assert not vad.feed(silence)


def test_vad_detects_silence_after_speech_unit() -> None:
    vad = VadState(silence_ms=40, threshold=500)
    speech = _pcm([2000, 1800, 2200, 1900] * 20)
    silence_frame = _pcm([0, 5] * 160)  # ~20 ms przy 16 kHz
    assert not vad.feed(speech)
    assert not vad.feed(silence_frame)
    assert vad.feed(silence_frame)


def test_audio_contract_pcm_16khz_mono_s16le_constants() -> None:
    """Kontrakt D-95: VAD i STT zakładają 16 kHz → 16 próbek / ms, s16le."""
    samples_per_ms = 16
    bytes_per_sample = 2
    frame_20ms = samples_per_ms * 20 * bytes_per_sample
    assert frame_20ms == 640
    chunk = _pcm([0] * (samples_per_ms * 20))
    assert len(chunk) == frame_20ms
    assert len(chunk) % 2 == 0
