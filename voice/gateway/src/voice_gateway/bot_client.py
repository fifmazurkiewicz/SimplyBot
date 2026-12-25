"""Klient kontraktu tury bot-core (ADR 0001 §2). Gateway nie podejmuje decyzji biznesowych."""

import json
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

import httpx
import logbuffer

CSRF_HEADER = "X-CSRF-Token"


class BotCoreError(Exception):
    """Błąd bot-core; `status` to kod HTTP (None = brak połączenia/zerwany strumień)."""

    def __init__(self, status: int | None) -> None:
        super().__init__(f"bot-core error (status={status})")
        self.status = status


@dataclass(frozen=True)
class CallerSession:
    """Sesja konta SimplyBota przekazana z handshake WS (D-61); gateway jej nie interpretuje."""

    cookie: str
    csrf_token: str

    def headers(self) -> dict[str, str]:
        return {"Cookie": self.cookie, CSRF_HEADER: self.csrf_token}


@dataclass(frozen=True)
class Created:
    conversation_id: str
    greeting: str


@dataclass(frozen=True)
class ProfileVoice:
    profile_id: str
    elevenlabs_voice_id: str
    speech_rate: float
    name: str = ""


@dataclass(frozen=True)
class BotEvent:
    kind: str  # sentence | filler | final
    data: dict[str, Any] = field(default_factory=dict)


class BotCoreClient:
    def __init__(self, http: httpx.AsyncClient, *, gateway_token: str = "") -> None:
        self._http = http
        self._gateway_token = gateway_token

    def _headers(self, session: CallerSession) -> dict[str, str]:
        headers = session.headers()
        context = logbuffer.current()
        if "request_id" in context:
            headers.update(logbuffer.correlation_headers())
        if self._gateway_token:
            headers["X-Gateway-Token"] = self._gateway_token
        return headers

    async def create_conversation(
        self,
        session: CallerSession,
        persona_id: str | None,
        profile_id: str | None = None,
        voice_mode: str | None = None,
        doc_group: str | None = None,
    ) -> Created:
        body: dict[str, Any] = {"channel": "voice"}
        if persona_id:
            body["persona_id"] = persona_id
        if profile_id:
            body["profile_id"] = profile_id
        if voice_mode:
            body["voice_mode"] = voice_mode
        if doc_group:
            body["doc_group"] = doc_group
        try:
            response = await self._http.post(
                "/v1/conversations", json=body, headers=self._headers(session)
            )
        except httpx.HTTPError as exc:
            raise BotCoreError(None) from exc
        if response.status_code != httpx.codes.CREATED:
            raise BotCoreError(response.status_code)
        data = response.json()
        return Created(data["conversation_id"], data["greeting"])

    async def profile_voices(self, cookie: str) -> list[ProfileVoice]:
        """Katalog profili z bot-core: sprawdza sesję (cookie) i daje głosy profili jako zapas."""
        headers = self._headers(CallerSession(cookie=cookie, csrf_token=""))
        try:
            response = await self._http.get("/v1/bot-profiles", headers=headers)
        except httpx.HTTPError as exc:
            raise BotCoreError(None) from exc
        if response.status_code != httpx.codes.OK:
            raise BotCoreError(response.status_code)
        return [
            ProfileVoice(
                str(row["id"]),
                str(row.get("elevenlabs_voice_id", "")),
                float(row.get("speech_rate", 1.0)),
                str(row.get("name", "")),
            )
            for row in response.json().get("profiles", [])
        ]

    async def voice_settings(self, session: CallerSession, profile_id: str | None) -> ProfileVoice:
        """F3: efektywny profil/głos/tempo konta z bot-core (jedno źródło prawdy)."""
        params = {"profile_id": profile_id} if profile_id else None
        try:
            response = await self._http.get(
                "/v1/me/voice-settings/effective",
                params=params,
                headers=self._headers(session),
            )
        except httpx.HTTPError as exc:
            raise BotCoreError(None) from exc
        if response.status_code != httpx.codes.OK:
            raise BotCoreError(response.status_code)
        data = response.json()
        return ProfileVoice(
            str(data["profile_id"]),
            str(data.get("elevenlabs_voice_id", "")),
            float(data.get("speech_rate", 1.0)),
        )

    async def turn(
        self,
        session: CallerSession,
        conversation_id: str,
        text: str,
        asr_confidence: float | None,
        *,
        client_latency_ms: dict[str, int] | None = None,
    ) -> AsyncIterator[BotEvent]:
        payload: dict[str, Any] = {"text": text}
        if asr_confidence is not None:
            payload["asr_confidence"] = asr_confidence
        if client_latency_ms:
            payload["client_latency_ms"] = client_latency_ms
        try:
            async with self._http.stream(
                "POST",
                f"/v1/conversations/{conversation_id}/turns",
                json=payload,
                headers=self._headers(session),
            ) as response:
                if response.status_code != httpx.codes.OK:
                    raise BotCoreError(response.status_code)
                async for event in _parse_sse(response.aiter_lines()):
                    yield event
        except httpx.HTTPError as exc:
            raise BotCoreError(None) from exc

    async def put_recording(
        self,
        session: CallerSession,
        conversation_id: str,
        data: bytes,
        *,
        content_type: str = "application/octet-stream",
    ) -> None:
        """Zapis nagrania rozmowy głosowej (VA-08); best-effort, bez eskalacji błędów."""
        headers = {**self._headers(session), "Content-Type": content_type}
        try:
            response = await self._http.put(
                f"/v1/conversations/{conversation_id}/recording",
                content=data,
                headers=headers,
            )
        except httpx.HTTPError:
            return
        if response.status_code not in (httpx.codes.OK, httpx.codes.NO_CONTENT):
            return

    async def put_turn_latency(
        self,
        session: CallerSession,
        conversation_id: str,
        request_id: str,
        latency: dict[str, int],
    ) -> None:
        """Czasy TTS do śladu tury (Debug, Langfuse); best-effort z krótkim limitem."""
        try:
            await self._http.put(
                f"/v1/conversations/{conversation_id}/turn-latency",
                json={"request_id": request_id, **latency},
                headers=self._headers(session),
                timeout=2.0,
            )
        except httpx.HTTPError:
            return

    async def interrupt(
        self, session: CallerSession, conversation_id: str, unspoken_sentences: list[str]
    ) -> None:
        """ADR 0001 §2 — bot-core może jeszcze nie mieć endpointu; pomijamy 404."""
        body = {"unspoken_sentences": unspoken_sentences}
        try:
            response = await self._http.post(
                f"/v1/conversations/{conversation_id}/interrupt",
                json=body,
                headers=self._headers(session),
            )
        except httpx.HTTPError:
            return
        if response.status_code in (httpx.codes.OK, httpx.codes.NO_CONTENT, httpx.codes.NOT_FOUND):
            return


async def _parse_sse(lines: AsyncIterator[str]) -> AsyncIterator[BotEvent]:
    kind = "message"
    data: list[str] = []
    async for line in lines:
        if line == "":
            if data:
                yield BotEvent(kind, _decode("\n".join(data)))
            kind, data = "message", []
        elif line.startswith("event:"):
            kind = line[6:].strip()
        elif line.startswith("data:"):
            data.append(line[5:].removeprefix(" "))
    if data:
        yield BotEvent(kind, _decode("\n".join(data)))


def _decode(raw: str) -> dict[str, Any]:
    try:
        decoded = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return decoded if isinstance(decoded, dict) else {}
