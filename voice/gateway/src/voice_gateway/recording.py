"""Bufory audio sesji głosowej (VA-08) — bez retencji poza magazynem rozmów."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class SessionRecording:
    chunks: list[bytes] = field(default_factory=list)
    size: int = 0
    truncated: bool = False

    def append(self, chunk: bytes, *, max_bytes: int) -> None:
        if not chunk:
            return
        if self.size + len(chunk) > max_bytes:
            self.truncated = True
            return
        self.chunks.append(chunk)
        self.size += len(chunk)

    def body(self) -> bytes:
        return b"".join(self.chunks)

    @property
    def empty(self) -> bool:
        return self.size == 0
