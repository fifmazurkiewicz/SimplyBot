"""Smoke / analiza nieciągłości ramek TTS (opcjonalnie live ElevenLabs).

Bez klucza: tylko lokalny packer + detektor skoków.
Z `VOICE_GATEWAY_ELEVENLABS_API_KEY` (+ opcjonalnie VOICE): krótkie TTS ≤ ~0,05 USD,
zapis WAV i asercja braku dużych skoków amplitudy na granicach 4800 B.
"""

from __future__ import annotations

import os
import struct
import wave
from pathlib import Path

import httpx
import pytest
from voice_gateway.pcm_frames import TTS_FRAME_BYTES, TTS_PCM_SAMPLE_RATE_HZ, pack_pcm16_frames

REPORT_DIR = (
    Path(__file__).resolve().parents[3] / ".agent" / "context" / "changes" / "voice-tts-crackle"
)
SMOKE_TEXT = "Dzień dobry, to krótki test syntezy."


def max_boundary_jump(pcm: bytes, frame_bytes: int = TTS_FRAME_BYTES) -> int:
    """Max |Δ| między ostatnią próbką ramki N a pierwszą N+1 (s16)."""
    if len(pcm) < frame_bytes + 2:
        return 0
    samples = memoryview(pcm)
    worst = 0
    for boundary in range(frame_bytes, len(pcm) - 1, frame_bytes):
        if boundary + 1 >= len(pcm):
            break
        left = struct.unpack_from("<h", samples, boundary - 2)[0]
        right = struct.unpack_from("<h", samples, boundary)[0]
        worst = max(worst, abs(left - right))
    return worst


def write_wav(path: Path, pcm: bytes, rate: int = TTS_PCM_SAMPLE_RATE_HZ) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(pcm)


def test_packer_odd_http_chunks_produce_even_frames() -> None:
    # Symulacja aiter_bytes z nieparzystymi granicami.
    chunks = [b"\x01", b"\x02\x03", b"\x04" * (TTS_FRAME_BYTES - 1), b"\x05\x06\x07"]
    frames = pack_pcm16_frames(chunks)
    assert all(len(f) % 2 == 0 for f in frames)
    assert all(len(f) == TTS_FRAME_BYTES for f in frames[:-1])
    joined = b"".join(frames)
    assert len(joined) % 2 == 0
    # Brak „dziury” próbki: ciągłość bajtów względem wejścia (bez paddingu).
    raw = b"".join(chunks)
    even = len(raw) - (len(raw) % 2)
    assert joined == raw[:even]


def test_synthetic_sine_boundary_jump_is_small() -> None:
    import math

    n = TTS_FRAME_BYTES // 2 * 5  # 500 ms
    pcm = bytearray()
    for i in range(n):
        v = int(12_000 * math.sin(2 * math.pi * i / 48))
        pcm.extend(struct.pack("<h", v))
    # Sztuczne pocięcie jak HTTP: 1 + 17 + 99 + reszta
    raw = bytes(pcm)
    pieces: list[bytes] = []
    i = 0
    sizes = (1, 17, 99, 513, 2048)
    for sz in sizes:
        pieces.append(raw[i : i + sz])
        i += sz
    pieces.append(raw[i:])
    packed = b"".join(pack_pcm16_frames(pieces))
    jump = max_boundary_jump(packed)
    # Ciągła sinusoida: skok na granicy ~ pochodna * 1 próbka, nie tysiące.
    assert jump < 2000, f"niespodziewany skok na granicy ramki: {jump}"


@pytest.mark.skipif(
    not os.environ.get("VOICE_GATEWAY_ELEVENLABS_API_KEY"),
    reason="brak VOICE_GATEWAY_ELEVENLABS_API_KEY — pomijam płatny smoke",
)
def test_live_elevenlabs_packed_wav_continuity(tmp_path: Path) -> None:
    key = os.environ["VOICE_GATEWAY_ELEVENLABS_API_KEY"]
    voice = os.environ.get("VOICE_GATEWAY_ELEVENLABS_VOICE_ID", "JBFqnCBsd6RMkjVDRZzb")
    chunks: list[bytes] = []
    with (
        httpx.Client(timeout=30.0) as http,
        http.stream(
            "POST",
            f"https://api.elevenlabs.io/v1/text-to-speech/{voice}/stream",
            params={"output_format": "pcm_24000"},
            headers={"xi-api-key": key},
            json={
                "text": SMOKE_TEXT,
                "model_id": "eleven_flash_v2_5",
                "language_code": "pl",
            },
        ) as response,
    ):
        assert response.status_code == 200, response.text
        for chunk in response.iter_bytes():
            if chunk:
                chunks.append(chunk)

    oddish = sum(1 for c in chunks if len(c) % 2)
    frames = pack_pcm16_frames(chunks)
    packed = b"".join(frames)
    assert packed, "pusty TTS"
    assert all(len(f) % 2 == 0 for f in frames)

    wav_path = REPORT_DIR / "smoke-tts-packed.wav"
    write_wav(wav_path, packed)
    # Kopia też w tmp pytest
    write_wav(tmp_path / "smoke-tts-packed.wav", packed)

    jump = max_boundary_jump(packed)
    report = REPORT_DIR / "smoke-report.md"
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    report.write_text(
        "\n".join(
            [
                "# Smoke TTS PCM (ElevenLabs → packer)",
                "",
                f"- tekst: `{SMOKE_TEXT}`",
                f"- surowe kawałki HTTP: {len(chunks)} (nieparzyste: {oddish})",
                f"- ramki po packerze: {len(frames)}, bajty={len(packed)}",
                f"- max |Δ| na granicach {TTS_FRAME_BYTES} B: **{jump}**",
                f"- WAV: `{wav_path}`",
                "",
                "Metoda: skok amplitudy między ostatnią próbką ramki N a pierwszą N+1.",
                "Dla ciągłej mowy oczekujemy skoku << pełnej skali int16 (32768);",
                "próg regresji 12000 (pół skali) — powyżej sugeruje rozcięcie próbki / dziurę.",
                "",
            ]
        ),
        encoding="utf-8",
    )
    assert jump < 12_000, f"duży skok na granicy ramki ({jump}) — możliwa nieciągłość"
