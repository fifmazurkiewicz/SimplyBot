"""Lista głosów ElevenLabs dla ekranów ustawień (klucz zostaje po stronie serwera)."""

from __future__ import annotations

import logging
import re
import time
from dataclasses import asdict, dataclass
from typing import Any

import httpx

log = logging.getLogger(__name__)

CACHE_TTL_S = 600.0
_VOICE_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")
_LANG = re.compile(r"[a-z]{2,3}")


@dataclass(frozen=True)
class Voice:
    id: str
    name: str
    language: str
    preview_url: str | None


def _language(row: dict[str, Any]) -> str:
    labels = row.get("labels")
    raw = labels.get("language") if isinstance(labels, dict) else None
    if not raw:
        verified = row.get("verified_languages")
        if isinstance(verified, list) and verified and isinstance(verified[0], dict):
            raw = verified[0].get("language")
    code = str(raw or "").strip().lower()[:3]
    return code if _LANG.fullmatch(code) else ""


def parse_voices(payload: Any) -> list[Voice]:
    """Polskie najpierw, potem alfabetycznie; odrzuca wpisy z niepoprawnym id i obce URL-e."""
    rows = payload.get("voices") if isinstance(payload, dict) else None
    voices: list[Voice] = []
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict) or not _VOICE_ID.fullmatch(str(row.get("voice_id", ""))):
            continue
        preview = row.get("preview_url")
        voices.append(
            Voice(
                id=str(row["voice_id"]),
                name=str(row.get("name") or row["voice_id"])[:80],
                language=_language(row),
                preview_url=preview
                if isinstance(preview, str) and preview.startswith("https://")
                else None,
            )
        )
    voices.sort(key=lambda v: (v.language != "pl", v.name.casefold()))
    return voices


class VoiceCatalog:
    """Cache 10 min listy z ElevenLabs; błąd dostawcy → `None` (wołający używa profili)."""

    def __init__(
        self, api_key: str, *, timeout_s: float = 10.0, http: httpx.AsyncClient | None = None
    ):
        self._key = api_key.strip()
        self._timeout_s = timeout_s
        self._http = http
        self._cached: tuple[float, list[Voice]] | None = None

    async def list(self) -> list[Voice] | None:
        if not self._key:
            return None
        now = time.monotonic()
        if self._cached and now - self._cached[0] < CACHE_TTL_S:
            return self._cached[1]
        try:
            client = self._http or httpx.AsyncClient(timeout=self._timeout_s)
            try:
                response = await client.get(
                    "https://api.elevenlabs.io/v1/voices", headers={"xi-api-key": self._key}
                )
            finally:
                if self._http is None:
                    await client.aclose()
            if response.status_code != httpx.codes.OK:
                log.warning("voice list failed status=%s", response.status_code)
                return None
            voices = parse_voices(response.json())
        except (httpx.HTTPError, ValueError):
            log.warning("voice list unavailable")
            return None
        self._cached = (now, voices)
        return voices


def to_json(voices: list[Voice]) -> list[dict[str, Any]]:
    return [asdict(v) for v in voices]
