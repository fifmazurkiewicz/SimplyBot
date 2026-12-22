"""Ręczne ID głosu ElevenLabs: weryfikacja i użycie w TTS tej rozmowy."""

import json
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from starlette.websockets import WebSocketDisconnect
from voice_gateway import app as app_module
from voice_gateway import voices
from voice_gateway.config import Settings
from voice_gateway.speech import StubTts

PROVIDER_VALUE = "-".join(["fake", "provider", "value"])
ORIGIN = "http://127.0.0.1:5173"
HEADERS = {"cookie": "sb_session=opaque", "origin": ORIGIN}
GOOD = "A" * 20
MISSING = "B" * 20


class Upstream:
    def __init__(self, voice_status: int = 200) -> None:
        self.voice_status = voice_status
        self.voice_calls: list[str] = []
        self.conversations = 0
        self.tts: list[tuple[str | None, float | None]] = []

    def bot(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/v1/bot-profiles":
            profile = {"id": "a", "elevenlabs_voice_id": "v_profile", "speech_rate": 1.2}
            return httpx.Response(200, json={"profiles": [profile]})
        if path == "/v1/me/voice-settings/effective":
            account = {"profile_id": "a", "elevenlabs_voice_id": "v_account", "speech_rate": 0.9}
            return httpx.Response(200, json=account)
        if path == "/v1/conversations":
            self.conversations += 1
            return httpx.Response(201, json={"conversation_id": "c1", "greeting": ""})
        return httpx.Response(204)

    def eleven(self, request: httpx.Request) -> httpx.Response:
        voice_id = request.url.path.rsplit("/", 1)[-1]
        self.voice_calls.append(voice_id)
        if voice_id == MISSING:
            return httpx.Response(400, json={"detail": {"status": "voice_not_found"}})
        return httpx.Response(self.voice_status, json={"voice_id": voice_id, "name": "Nova"})


@pytest.fixture
def up(monkeypatch: pytest.MonkeyPatch) -> Upstream:
    upstream = Upstream()

    def fake_tts(_cfg: Settings, **kwargs: Any) -> StubTts:
        if kwargs:
            upstream.tts.append((kwargs["elevenlabs_voice_id"], kwargs["speech_rate"]))
        return StubTts()

    monkeypatch.setattr(app_module, "build_tts", fake_tts)
    return upstream


def make(up: Upstream, credential: str = PROVIDER_VALUE) -> TestClient:
    app = app_module.create_app(
        Settings(_env_file=None, elevenlabs_api_key=SecretStr(credential)),
        http=httpx.AsyncClient(transport=httpx.MockTransport(up.bot), base_url="http://bot-core"),
        elevenlabs_http=httpx.AsyncClient(transport=httpx.MockTransport(up.eleven)),
    )
    return TestClient(app)


def start(client: TestClient, **extra: Any) -> dict[str, Any]:
    with client.websocket_connect("/v1/voice/ws", headers=HEADERS) as ws:
        ws.send_text(json.dumps({"type": "start", "csrf_token": "t", **extra}))
        message: dict[str, Any] = ws.receive_json()
        if message["type"] == "ready":
            ws.send_text(json.dumps({"type": "end"}))
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()
        return message


def test_existing_voice_id_is_confirmed_with_its_name(up: Upstream) -> None:
    with make(up) as client:
        response = client.get(f"/v1/voice/voices/{GOOD}", headers=HEADERS)
    assert response.status_code == 200
    assert response.json()["name"] == "Nova"
    assert PROVIDER_VALUE not in response.text


@pytest.mark.parametrize(
    ("provider_status", "voice_id", "status", "code"),
    [
        (200, MISSING, 404, "voice_not_found"),
        (401, GOOD, 503, "voice_check_unavailable"),
        (403, GOOD, 422, "voice_no_access"),
        (500, GOOD, 503, "voice_check_unavailable"),
    ],
)
def test_rejected_voice_gives_a_readable_code_and_never_logs_out(
    up: Upstream, provider_status: int, voice_id: str, status: int, code: str
) -> None:
    up.voice_status = provider_status
    with make(up) as client:
        response = client.get(f"/v1/voice/voices/{voice_id}", headers=HEADERS)
    assert (response.status_code, response.json()["detail"]["code"]) == (status, code)


@pytest.mark.parametrize("voice_id", ["short", "A" * 41, "abc_def-ghij", "..%2F..%2Fuser"])
def test_bad_format_is_rejected_without_asking_the_provider(up: Upstream, voice_id: str) -> None:
    with make(up) as client:
        response = client.get(f"/v1/voice/voices/{voice_id}", headers=HEADERS)
    assert response.status_code in (404, 422)
    assert up.voice_calls == []


def test_check_needs_a_session_and_is_rate_limited(up: Upstream) -> None:
    with make(up) as client:
        assert client.get(f"/v1/voice/voices/{GOOD}").status_code == 401
        codes = [
            client.get(f"/v1/voice/voices/{MISSING}", headers=HEADERS).status_code
            for _ in range(voices.VOICE_CHECKS_PER_MINUTE + 1)
        ]
    assert codes[-2:] == [404, 429]


def test_call_without_overrides_uses_account_settings(up: Upstream) -> None:
    with make(up) as client:
        assert start(client)["type"] == "ready"
    assert up.tts == [("v_account", 0.9)]
    assert up.voice_calls == []


def test_call_speaks_with_the_voice_id_chosen_for_it(up: Upstream) -> None:
    with make(up) as client:
        assert start(client, elevenlabs_voice_id=GOOD, speech_rate=1.5)["type"] == "ready"
    assert up.tts == [(GOOD, 1.5)]


def test_call_can_return_to_profile_voice_and_rate(up: Upstream) -> None:
    with make(up) as client:
        start(client, elevenlabs_voice_id=None, speech_rate=None)
    assert up.tts == [("v_profile", 1.2)]


@pytest.mark.parametrize(
    ("voice_id", "code"), [(MISSING, "voice_not_found"), ("bad id!", "invalid_voice_id")]
)
def test_call_with_wrong_voice_id_stops_before_a_conversation_exists(
    up: Upstream, voice_id: str, code: str
) -> None:
    with make(up) as client:
        assert start(client, elevenlabs_voice_id=voice_id) == {"type": "error", "code": code}
    assert up.conversations == 0


def test_provider_outage_does_not_block_the_call(up: Upstream) -> None:
    up.voice_status = 500
    with make(up) as client:
        assert start(client, elevenlabs_voice_id=GOOD)["type"] == "ready"
    assert up.tts == [(GOOD, 0.9)]


def test_call_start_counts_against_the_same_check_limit(up: Upstream) -> None:
    with make(up) as client:
        for _ in range(voices.VOICE_CHECKS_PER_MINUTE):
            client.get(f"/v1/voice/voices/{MISSING}", headers=HEADERS)
        start(client, elevenlabs_voice_id=GOOD)
    assert len(up.voice_calls) == voices.VOICE_CHECKS_PER_MINUTE
