"""Ramki PCM16 LE: wyrównanie do próbki + stały rozmiar dla TTS → UI.

HTTP `aiter_bytes` może ciąć w środku próbki (nieparzysta długość). UI odrzuca
takie ramki albo gra z przesunięciem → trzaski. Przenosimy resztę do bufora.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterable

# Kontrakt TTS ElevenLabs → UI (docs/voice-gateway.md).
TTS_PCM_SAMPLE_RATE_HZ = 24_000
TTS_FRAME_MS = 100
# 100 ms @ 24 kHz mono s16le = 4800 B (parzyste).
TTS_FRAME_BYTES = TTS_PCM_SAMPLE_RATE_HZ * TTS_FRAME_MS // 1000 * 2


class Pcm16FramePacker:
    """Akumulator: emituje pełne ramki `frame_bytes`, resztę na `flush`."""

    def __init__(self, frame_bytes: int = TTS_FRAME_BYTES) -> None:
        if frame_bytes < 2 or frame_bytes % 2:
            raise ValueError("frame_bytes must be a positive even PCM16 size")
        self.frame_bytes = frame_bytes
        self._buf = bytearray()

    def push(self, chunk: bytes | bytearray | memoryview) -> list[bytes]:
        if not chunk:
            return []
        self._buf.extend(chunk)
        out: list[bytes] = []
        while len(self._buf) >= self.frame_bytes:
            out.append(bytes(self._buf[: self.frame_bytes]))
            del self._buf[: self.frame_bytes]
        return out

    def flush(self) -> list[bytes]:
        """Ostatnia reszta wyrównana do próbki; niepełną próbkę (1 B) odrzucamy."""
        if len(self._buf) < 2:
            self._buf.clear()
            return []
        even = len(self._buf) - (len(self._buf) % 2)
        frame = bytes(self._buf[:even])
        self._buf.clear()
        return [frame]


def pack_pcm16_frames(
    chunks: Iterable[bytes],
    *,
    frame_bytes: int = TTS_FRAME_BYTES,
) -> list[bytes]:
    """Synchroniczna wersja (testy): kawałki → ramki wyrównane."""
    packer = Pcm16FramePacker(frame_bytes)
    frames: list[bytes] = []
    for chunk in chunks:
        frames.extend(packer.push(chunk))
    frames.extend(packer.flush())
    return frames


async def iter_pcm16_frames(
    chunks: AsyncIterator[bytes],
    *,
    frame_bytes: int = TTS_FRAME_BYTES,
) -> AsyncIterator[bytes]:
    packer = Pcm16FramePacker(frame_bytes)
    async for chunk in chunks:
        for frame in packer.push(chunk):
            yield frame
    for frame in packer.flush():
        yield frame
