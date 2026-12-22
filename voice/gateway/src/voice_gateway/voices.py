"""Lista głosów ElevenLabs dla ekranów ustawień (klucz zostaje po stronie serwera)."""

from __future__ import annotations

import logging
import re
import time
from dataclasses import asdict, dataclass
from hashlib import sha256
from typing import Any

import httpx

log = logging.getLogger(__name__)

CACHE_TTL_S = 600.0
# Sprawdzanie ID głosu pyta ElevenLabs naszym kluczem — limit na sesję (HTTP i start rozmowy).
VOICE_CHECKS_PER_MINUTE = 20
_VOICE_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")
_LANG = re.compile(r"[a-z]{2,3}")
# ID wpisywane ręcznie (biblioteka ElevenLabs): same litery i cyfry; trafia do ścieżki URL.
MANUAL_VOICE_ID = re.compile(r"[A-Za-z0-9]{10,40}")


class VoiceCheckError(Exception):
    """Powód odrzucenia ID: kod dla UI i status HTTP. Nigdy 401 (nie wylogowuje, SB-voices-401)."""

    def __init__(self, code: str, status: int) -> None:
        super().__init__(code)
        self.code = code
        self.status = status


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
        self._checked: dict[str, tuple[float, Voice]] = {}
        self._calls: dict[str, list[float]] = {}

    def _allow(self, caller: str, now: float) -> bool:
        if len(self._calls) >= 1024:
            self._calls.clear()
        key = sha256(caller.encode()).hexdigest()
        recent = [t for t in self._calls.get(key, []) if now - t < 60]
        allowed = len(recent) < VOICE_CHECKS_PER_MINUTE
        self._calls[key] = [*recent, now] if allowed else recent
        return allowed

    async def _get(self, path: str) -> httpx.Response:
        client = self._http or httpx.AsyncClient(timeout=self._timeout_s)
        try:
            return await client.get(
                f"https://api.elevenlabs.io/v1/{path}", headers={"xi-api-key": self._key}
            )
        finally:
            if self._http is None:
                await client.aclose()

    async def check(self, voice_id: str, caller: str) -> Voice:
        """Czy głos o tym ID istnieje i jest dostępny dla naszego klucza (GET voice)."""
        if not MANUAL_VOICE_ID.fullmatch(voice_id):
            raise VoiceCheckError("invalid_voice_id", 422)
        if not self._key:
            raise VoiceCheckError("voice_check_unavailable", 503)
        now = time.monotonic()
        known = self._checked.get(voice_id)
        if known and now - known[0] < CACHE_TTL_S:
            return known[1]
        if not self._allow(caller, now):
            raise VoiceCheckError("voice_check_limit", 429)
        try:
            response = await self._get(f"voices/{voice_id}")
            if response.status_code in (400, 404, 422):
                raise VoiceCheckError("voice_not_found", 404)
            # 401 dotyczy naszego klucza (np. bez prawa odczytu głosów), nie tego głosu.
            if response.status_code == 403:
                log.warning("voice check denied status=%s", response.status_code)
                raise VoiceCheckError("voice_no_access", 422)
            if response.status_code != httpx.codes.OK:
                log.warning("voice check failed status=%s", response.status_code)
                raise VoiceCheckError("voice_check_unavailable", 503)
            found = parse_voices({"voices": [response.json()]})
        except (httpx.HTTPError, ValueError):
            log.warning("voice check unavailable")
            raise VoiceCheckError("voice_check_unavailable", 503) from None
        if not found:
            raise VoiceCheckError("voice_check_unavailable", 503)
        if len(self._checked) >= 256:
            self._checked.clear()
        self._checked[voice_id] = (now, found[0])
        return found[0]

    async def list(self) -> list[Voice] | None:
        if not self._key:
            return None
        now = time.monotonic()
        if self._cached and now - self._cached[0] < CACHE_TTL_S:
            return self._cached[1]
        try:
            response = await self._get("voices")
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
