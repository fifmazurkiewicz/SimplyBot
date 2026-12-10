"""Ramki TTS PCM16: wyrównanie do próbki przy nieparzystych kawałkach HTTP."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

from voice_gateway.pcm_frames import (
    TTS_FRAME_BYTES,
    Pcm16FramePacker,
    iter_pcm16_frames,
    pack_pcm16_frames,
)


def test_odd_http_chunks_never_emit_odd_frame_and_carry_byte() -> None:
    # Symulacja aiter_bytes: 1 + 4800 + 1 → pełna ramka 4800, potem flush 2 B.
    frames = pack_pcm16_frames([b"\x01", b"\x02" * TTS_FRAME_BYTES, b"\x03"])
    assert all(len(f) % 2 == 0 for f in frames)
    assert len(frames[0]) == TTS_FRAME_BYTES
    # Pierwszy bajt \x01 przeniesiony: ramka zaczyna się od \x01\x02…
    assert frames[0][:2] == b"\x01\x02"
    # Po emit 4800 z bufora [01]+[02]*4800 = 4801 B → emit 4800, buf=1 (\x02)
    # + \x03 → buf=\x02\x03, flush (parzyste).
    assert frames[-1] == b"\x02\x03"
    assert sum(len(f) for f in frames) == TTS_FRAME_BYTES + 2


def test_short_stream_flushes_sample_aligned_remainder() -> None:
    # 3 B → pełna próbka + odrzucony bajt.
    assert pack_pcm16_frames([b"\x10\x20\x30"]) == [b"\x10\x20"]
    assert pack_pcm16_frames([b"\xff"]) == []


def test_exact_frame_size_is_single_frame_no_pad() -> None:
    payload = b"\x07" * TTS_FRAME_BYTES
    assert pack_pcm16_frames([payload]) == [payload]


def test_packer_push_flush_matches_helper() -> None:
    chunks = [b"\xaa", b"\xbb" * 100, b"\xcc"]
    packer = Pcm16FramePacker(frame_bytes=64)
    out: list[bytes] = []
    for c in chunks:
        out.extend(packer.push(c))
    out.extend(packer.flush())
    assert out == pack_pcm16_frames(chunks, frame_bytes=64)
    assert all(len(f) % 2 == 0 for f in out)


def test_async_iter_pcm16_frames_repacks_odd_chunks() -> None:
    async def raw() -> AsyncIterator[bytes]:
        yield b"\x01"
        yield b"\x02" * 10
        yield b"\x03"

    async def run() -> list[bytes]:
        return [f async for f in iter_pcm16_frames(raw(), frame_bytes=8)]

    frames = asyncio.run(run())
    assert all(len(f) % 2 == 0 for f in frames)
    joined = b"".join(frames)
    # 1+10+1 = 12 (parzyste) → bez straty
    assert len(joined) == 12
    assert joined[0:2] == b"\x01\x02"
