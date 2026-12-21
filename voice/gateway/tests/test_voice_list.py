"""GET /v1/voice/voices: lista głosów do ustawień; klucz ElevenLabs zostaje na serwerze."""

from typing import Any

import httpx
from fastapi.testclient import TestClient
from pydantic import SecretStr
from voice_gateway.app import create_app
from voice_gateway.config import Settings

PROVIDER_VALUE = "-".join(["fake", "provider", "value"])
COOKIE = {"cookie": "sb_session=opaque"}
ELEVEN = {
    "voices": [
        {
            "voice_id": "en1",
            "name": "Zed",
            "labels": {"language": "en"},
            "preview_url": "https://x/en.mp3",
        },
        {
            "voice_id": "pl2",
            "name": "Zofia",
            "labels": {"language": "pl"},
            "preview_url": "https://x/pl2.mp3",
        },
        {
            "voice_id": "pl1",
            "name": "Adam",
            "verified_languages": [{"language": "pl"}],
            "preview_url": "http://insecure/a.mp3",
        },
        {"voice_id": "bad id!", "name": "Broken"},
    ]
}


class Upstream:
    def __init__(self) -> None:
        self.eleven_calls = 0
        self.eleven_status = 200
        self.profiles_status = 200
        self.seen_headers: list[str | None] = []

    def bot(self, request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/bot-profiles"
        if self.profiles_status != 200:
            return httpx.Response(self.profiles_status)
        return httpx.Response(
            200,
            json={
                "profiles": [
                    {
                        "id": "a",
                        "name": "Marek",
                        "default": True,
                        "elevenlabs_voice_id": "v_a",
                        "speech_rate": 1.0,
                    },
                    {
                        "id": "b",
                        "name": "Ola",
                        "default": False,
                        "elevenlabs_voice_id": "v_a",
                        "speech_rate": 1.1,
                    },
                    {"id": "c", "name": "Bez głosu", "default": False},
                ],
                "default_profile_id": "a",
            },
        )

    def eleven(self, request: httpx.Request) -> httpx.Response:
        self.eleven_calls += 1
        self.seen_headers.append(request.headers.get("xi-api-key"))
        return httpx.Response(self.eleven_status, json=ELEVEN)


def make(up: Upstream, credential: str = PROVIDER_VALUE) -> TestClient:
    app = create_app(
        Settings(_env_file=None, elevenlabs_api_key=SecretStr(credential)),
        http=httpx.AsyncClient(transport=httpx.MockTransport(up.bot), base_url="http://bot-core"),
        elevenlabs_http=httpx.AsyncClient(transport=httpx.MockTransport(up.eleven)),
    )
    return TestClient(app)


def get(client: TestClient) -> Any:
    return client.get("/v1/voice/voices", headers=COOKIE)


def test_polish_voices_first_then_alphabetical_with_safe_previews() -> None:
    up = Upstream()
    with make(up) as client:
        body = get(client).json()
    assert body["source"] == "elevenlabs"
    assert [v["id"] for v in body["voices"]] == ["pl1", "pl2", "en1"]
    assert body["voices"][0]["preview_url"] is None  # http:// odrzucone
    assert body["voices"][1]["preview_url"] == "https://x/pl2.mp3"
    assert PROVIDER_VALUE not in str(body) and up.seen_headers == [PROVIDER_VALUE]


def test_list_is_cached_for_ten_minutes() -> None:
    up = Upstream()
    with make(up) as client:
        get(client)
        get(client)
    assert up.eleven_calls == 1


def test_without_key_falls_back_to_unique_profile_voices() -> None:
    up = Upstream()
    with make(up, credential="") as client:
        body = get(client).json()
    assert up.eleven_calls == 0
    assert body == {
        "source": "profiles",
        "voices": [{"id": "v_a", "name": "Marek", "language": "", "preview_url": None}],
    }


def test_provider_failure_falls_back_to_profiles() -> None:
    up = Upstream()
    up.eleven_status = 500
    with make(up) as client:
        body = get(client).json()
    assert body["source"] == "profiles"


def test_requires_a_valid_session() -> None:
    up = Upstream()
    with make(up) as client:
        assert client.get("/v1/voice/voices").status_code == 401
        up.profiles_status = 401
        assert get(client).status_code == 401
        up.profiles_status = 500
        assert get(client).status_code == 502
    assert up.eleven_calls == 0  # bez sesji nie dotykamy ElevenLabs
