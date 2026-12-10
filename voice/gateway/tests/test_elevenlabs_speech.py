"""Kontrakt ElevenLabs: syntetyczne PCM i transporty offline, bez płatnych callów."""

import asyncio
import base64
import json
from typing import Any
from unittest.mock import patch

import httpx
import pytest
from pydantic import SecretStr
from voice_gateway.config import Settings
from voice_gateway.speech import (
    ElevenLabsStt,
    ElevenLabsTts,
    SpeechError,
    StubStt,
    StubTts,
    build_stt,
    build_tts,
)


def test_missing_credentials_keep_gateway_on_stubs() -> None:
    cfg = Settings(
        _env_file=None,
        stt_backend="elevenlabs",
        tts_backend="elevenlabs",
        elevenlabs_api_key=SecretStr(""),
    )
    assert isinstance(build_stt(cfg), StubStt)
    assert isinstance(build_tts(cfg), StubTts)


class FakeSocket:
    def __init__(self, result: dict[str, Any]) -> None:
        self.sent: list[dict[str, Any]] = []
        self.commit = asyncio.Event()
        self.result = result

    async def send(self, raw: str) -> None:
        message = json.loads(raw)
        self.sent.append(message)
        if message.get("commit"):
            self.commit.set()

    async def close(self) -> None:
        pass

    async def recv(self) -> str:
        await self.commit.wait()
        return json.dumps(self.result)


def test_stt_streams_pcm_before_commit_and_returns_polish_final() -> None:
    async def run() -> None:
        socket = FakeSocket({"message_type": "committed_transcript", "text": "Zablokuj kartę."})

        async def connect(url: str, **kwargs: Any) -> Any:
            assert "language_code=pl" in url and "audio_format=pcm_16000" in url
            assert kwargs["additional_headers"] == {"xi-api-key": "synthetic-key"}
            return socket

        with patch("voice_gateway.speech.connect", connect):
            async with ElevenLabsStt("synthetic-key", 1).open() as stream:
                await stream.send(b"\x00\x00" * 1600)
                assert base64.b64decode(socket.sent[0]["audio_base_64"]) == b"\x00\x00" * 1600
                assert not socket.commit.is_set()
                assert (await stream.finish()).text == "Zablokuj kartę."
        assert socket.sent[-1]["commit"] is True

    asyncio.run(run())


@pytest.mark.parametrize(
    "result",
    [
        {"message_type": "auth_error", "error": "PRIVATE"},
        {"message_type": "committed_transcript", "text": 123},
    ],
)
def test_stt_provider_errors_are_sanitized(result: dict[str, Any]) -> None:
    async def run() -> None:
        async def connect(*args: Any, **kwargs: Any) -> Any:
            return FakeSocket(result)

        with (
            patch("voice_gateway.speech.connect", connect),
            pytest.raises(SpeechError, match="speech_unavailable") as error,
        ):
            async with ElevenLabsStt("synthetic-key", 1).open() as stream:
                await stream.finish()
        assert "PRIVATE" not in str(error.value)
        if result.get("message_type") == "committed_transcript":
            assert error.value.reason == "stt_bad_event"
        else:
            assert error.value.reason.startswith("stt_event:")

    asyncio.run(run())


class AudioStream(httpx.AsyncByteStream):
    def __init__(self) -> None:
        self.release = asyncio.Event()
        self.closed = False

    async def __aiter__(self) -> Any:
        yield b"\x01\x00"
        await self.release.wait()
        yield b"\x02\x00"

    async def aclose(self) -> None:
        self.closed = True


def test_tts_yields_first_audio_before_provider_finishes() -> None:
    async def run() -> None:
        audio = AudioStream()

        def handler(request: httpx.Request) -> httpx.Response:
            assert request.headers["xi-api-key"] == "synthetic-key"
            assert request.url.params["output_format"] == "pcm_24000"
            assert request.url.path == "/v1/text-to-speech/polish-voice/stream"
            assert json.loads(request.content) == {
                "text": "Dzień dobry.",
                "model_id": "eleven_flash_v2_5",
                "language_code": "pl",
                "voice_settings": {"speed": 1.0},
            }
            return httpx.Response(200, stream=audio)

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            stream = ElevenLabsTts("synthetic-key", "polish-voice", 1, http=http).synthesize(
                "Dzień dobry."
            )
            assert await anext(stream) == b"\x01\x00"
            audio.release.set()
            assert await anext(stream) == b"\x02\x00"
            with pytest.raises(StopAsyncIteration):
                await anext(stream)
        assert audio.closed

    asyncio.run(run())


@pytest.mark.parametrize("status", [401, 429, 500])
def test_tts_rejects_error_body_without_leaking_or_retry(
    status: int, caplog: pytest.LogCaptureFixture
) -> None:
    async def run() -> None:
        calls = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            return httpx.Response(status, text="PRIVATE transcript synthetic-key")

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            with pytest.raises(SpeechError, match="speech_unavailable"):
                async for _ in ElevenLabsTts("synthetic-key", "voice", 1, http=http).synthesize(
                    "PRIVATE"
                ):
                    pytest.fail("error body became audio")
        assert len(calls) == 1

    asyncio.run(run())
    assert "PRIVATE" not in caplog.text and "synthetic-key" not in caplog.text


def test_stt_timeout_closes_provider_and_sanitizes_exception() -> None:
    async def run() -> None:
        class SilentSocket(FakeSocket):
            closed = False

            async def recv(self) -> str:
                await asyncio.Event().wait()
                return ""

            async def close(self) -> None:
                self.closed = True

        socket = SilentSocket({})

        async def connect(*args: Any, **kwargs: Any) -> Any:
            return socket

        with patch("voice_gateway.speech.connect", connect), pytest.raises(SpeechError):
            async with ElevenLabsStt("synthetic-key", 0.01).open() as stream:
                await stream.finish()
        assert socket.closed

    asyncio.run(run())


def test_stt_transport_failure_is_sanitized() -> None:
    async def run() -> None:
        async def connect(*args: Any, **kwargs: Any) -> Any:
            raise OSError("PRIVATE synthetic-key")

        with patch("voice_gateway.speech.connect", connect), pytest.raises(SpeechError) as error:
            async with ElevenLabsStt("synthetic-key", 1).open():
                pytest.fail("failed handshake opened a stream")
        assert str(error.value) == "speech_unavailable"
        assert error.value.__suppress_context__

    asyncio.run(run())


def test_tts_timeout_closes_partial_audio_stream() -> None:
    async def run() -> None:
        audio = AudioStream()
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(lambda _: httpx.Response(200, stream=audio))
        ) as http:
            stream = ElevenLabsTts("synthetic-key", "voice", 0.01, http=http).synthesize("Test")
            assert await anext(stream) == b"\x01\x00"
            with pytest.raises(SpeechError):
                await anext(stream)
        assert audio.closed

    asyncio.run(run())


def test_stt_ignores_partials_and_rejects_incomplete_pcm_sample() -> None:
    async def run() -> None:
        class PartialSocket(FakeSocket):
            partial = True

            async def recv(self) -> str:
                if self.partial:
                    self.partial = False
                    return json.dumps({"message_type": "partial_transcript", "text": "Niepełne"})
                return await super().recv()

        socket = PartialSocket({"message_type": "committed_transcript", "text": "Gotowe"})

        async def connect(*args: Any, **kwargs: Any) -> Any:
            return socket

        with patch("voice_gateway.speech.connect", connect):
            async with ElevenLabsStt("synthetic-key", 1).open() as stream:
                await stream.send(b"\x00\x00")
                assert (await stream.finish()).text == "Gotowe"
            async with ElevenLabsStt("synthetic-key", 1).open() as stream:
                with pytest.raises(SpeechError) as odd:
                    await stream.send(b"\x00")
                assert odd.value.reason == "pcm_odd_bytes"

    asyncio.run(run())


def test_stt_rejects_audio_above_thirty_seconds_before_sending() -> None:
    async def run() -> None:
        socket = FakeSocket({"message_type": "committed_transcript", "text": "Gotowe"})

        async def connect(*args: Any, **kwargs: Any) -> Any:
            return socket

        with patch("voice_gateway.speech.connect", connect):
            async with ElevenLabsStt("synthetic-key", 1).open() as stream:
                await stream.send(b"\x00\x00" * (16000 * 30))
                assert len(socket.sent) == 1
                with pytest.raises(SpeechError) as too_long:
                    await stream.send(b"\x00\x00")
                assert too_long.value.reason == "stt_too_long"
                assert len(socket.sent) == 1

    asyncio.run(run())


def test_tts_consumer_cancel_closes_shared_response_immediately() -> None:
    async def run() -> None:
        audio = AudioStream()
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(lambda _: httpx.Response(200, stream=audio))
        ) as http:
            stream = ElevenLabsTts("synthetic-key", "voice", 1, http=http).synthesize("Test")
            assert await anext(stream) == b"\x01\x00"
            await stream.aclose()
            assert audio.closed

    asyncio.run(run())


def test_tts_failure_reason_has_status_and_provider_code_but_no_content() -> None:
    """Live: 401 quota_exceeded wyglądało jak awaria; w logu ma być sama techniczna przyczyna."""

    async def run() -> SpeechError:
        body = {"detail": {"status": "quota_exceeded", "message": "PRIVATE synthetic-key"}}
        transport = httpx.MockTransport(lambda _: httpx.Response(401, json=body))
        async with httpx.AsyncClient(transport=transport) as http:
            with pytest.raises(SpeechError) as caught:
                async for _ in ElevenLabsTts("synthetic-key", "voice", 1, http=http).synthesize(
                    "PRIVATE"
                ):
                    pytest.fail("error body became audio")
        return caught.value

    error = asyncio.run(run())

    assert error.reason == "tts_http:401:quota_exceeded"
    assert "PRIVATE" not in error.reason and "synthetic-key" not in error.reason
