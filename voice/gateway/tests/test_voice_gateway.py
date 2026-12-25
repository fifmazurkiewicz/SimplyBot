"""Pion VA-02 bez sieci: bot-core to `httpx.MockTransport` z kontraktem SSE z ADR 0001 §2."""

import json
import struct
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from starlette.websockets import WebSocketDisconnect
from voice_gateway.app import PREROLL_BYTES, create_app
from voice_gateway.config import Settings
from voice_gateway.speech import STT_MAX_AUDIO_BYTES, SpeechError, StubTts, Transcript

ORIGIN = "http://127.0.0.1:5173"
COOKIE = "sb_session=opaque-session"
START = {
    "type": "start",
    "csrf_token": "csrf-1",
    "persona_id": "p1",
    "voice_mode": "chained_elevenlabs",
}


def sse(*events: tuple[str, dict[str, Any]]) -> bytes:
    return "".join(f"event: {k}\ndata: {json.dumps(d)}\n\n" for k, d in events).encode()


class FakeBotCore:
    """Zapisuje wywołania; `turn_body` podmienia strumień tury."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.create_status = 201
        self.voice_status = 200
        self.turn_status = 200
        self.turn_body = sse(
            ("sentence", {"text": "Blokuję kartę."}),
            ("sentence", {"text": "Czy potwierdzasz?"}),
            (
                "final",
                {
                    "intent": "block_card",
                    "route": "action",
                    "end_conversation": False,
                    "escalation_reason": None,
                    "citations": [],
                    "knowledge_answer": "SECRET",
                    "latency_ms": {"classify_ms": 1, "turn_total_ms": 5},
                },
            ),
        )

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path
        if path == "/v1/me/voice-settings/effective":
            if self.voice_status != 200:
                return httpx.Response(self.voice_status)
            return httpx.Response(
                200,
                json={
                    "profile_id": request.url.params.get("profile_id") or "prof_account",
                    "elevenlabs_voice_id": "voice_from_account",
                    "speech_rate": 1.25,
                },
            )
        if path == "/v1/conversations":
            if self.create_status != 201:
                return httpx.Response(self.create_status)
            return httpx.Response(
                201,
                json={
                    "conversation_id": "c1",
                    "greeting": "W czym mogę pomóc?",
                    "persona_id": "p1",
                },
            )
        if path.endswith("/recording"):
            return httpx.Response(204)
        if path.endswith("/turn-latency"):
            return httpx.Response(204)
        if path.endswith("/interrupt"):
            return httpx.Response(204)
        if path.endswith("/turns"):
            if self.turn_status != 200:
                return httpx.Response(self.turn_status)
            return httpx.Response(
                200, content=self.turn_body, headers={"content-type": "text/event-stream"}
            )
        return httpx.Response(404)


@pytest.fixture
def bot() -> FakeBotCore:
    return FakeBotCore()


@pytest.fixture
def client(bot: FakeBotCore) -> Iterator[TestClient]:
    http = httpx.AsyncClient(transport=httpx.MockTransport(bot), base_url="http://bot-core")
    # `_env_file=None`: lokalne `.env` z elevenlabs nie może psuć testów offline.
    app = create_app(
        Settings(
            _env_file=None,
            service_token=SecretStr("test-gateway"),
            max_frame_bytes=16,
            max_utterance_bytes=32,
        ),
        http=http,
    )
    with TestClient(app) as c:
        yield c


def connect(client: TestClient, origin: str | None = ORIGIN, cookie: str | None = COOKIE) -> Any:
    headers = {k: v for k, v in (("origin", origin), ("cookie", cookie)) if v}
    return client.websocket_connect("/v1/voice/ws", headers=headers)


def say(ws: Any, text: str) -> None:
    ws.send_bytes(text.encode())
    ws.send_json({"type": "end_of_speech"})


def test_greeting_and_one_turn_reach_caller_as_text_and_audio(
    client: TestClient, bot: FakeBotCore
) -> None:
    with connect(client) as ws:
        ws.send_json(START)
        assert ws.receive_json() == {
            "type": "ready",
            "conversation_id": "c1",
            "max_call_s": 180.0,
        }
        assert ws.receive_json() == {"type": "sentence", "text": "W czym mogę pomóc?"}
        assert ws.receive_bytes() == "W czym mogę pomóc?".encode()

        say(ws, "zablokuj kartę")
        assert ws.receive_json() == {
            "type": "transcript",
            "text": "zablokuj kartę",
            "confidence": 1.0,
        }
        assert ws.receive_json() == {"type": "sentence", "text": "Blokuję kartę."}
        assert ws.receive_bytes() == "Blokuję kartę.".encode()
        assert ws.receive_json()["text"] == "Czy potwierdzasz?"
        ws.receive_bytes()
        final = ws.receive_json()
    # bot-core dostał kanał voice, tekst po STT i sesję konta; gateway nie przepuszcza treści final.
    recording = next((req for req in bot.requests if req.url.path.endswith("/recording")), None)
    assert recording is not None
    assert recording.method == "PUT"
    assert b"zablokuj kart" in recording.content

    for req in bot.requests:
        assert req.headers["x-gateway-token"] == "test-gateway"
        assert req.headers["cookie"] == COOKIE
        assert req.headers["x-csrf-token"] == "csrf-1"

    api_calls = [req for req in bot.requests if not req.url.path.endswith("/recording")]
    voice, create, turn = api_calls[0], api_calls[1], api_calls[2]
    assert voice.url.path == "/v1/me/voice-settings/effective"
    assert voice.headers["cookie"] == COOKIE
    assert json.loads(create.content) == {
        "channel": "voice",
        "persona_id": "p1",
        "profile_id": "prof_account",
        "voice_mode": "chained_elevenlabs",
    }
    assert create.headers["cookie"] == COOKIE and create.headers["x-csrf-token"] == "csrf-1"
    turn_body = json.loads(turn.content)
    assert turn_body["text"] == "zablokuj kartę"
    assert turn_body["asr_confidence"] == 1.0
    assert isinstance(turn_body.get("client_latency_ms"), dict)
    assert "stt_ms" in turn_body["client_latency_ms"]
    assert turn.url.path == "/v1/conversations/c1/turns"
    assert final["type"] == "final"
    assert final["intent"] == "block_card"
    assert final["route"] == "action"
    assert final["end_conversation"] is False
    assert final["escalation_reason"] is None
    latency = final.get("latency_ms")
    assert isinstance(latency, dict)
    assert latency.get("classify_ms") == 1
    assert "stt_ms" in latency and "tts_ms" in latency


def test_filler_is_forwarded_and_end_conversation_closes_normally(
    client: TestClient, bot: FakeBotCore
) -> None:
    filler = "Chwileczkę, sprawdzam."
    bot.turn_body = sse(
        ("filler", {"text": filler}),
        ("sentence", {"text": "Do widzenia."}),
        ("final", {"intent": "bye", "route": "meta", "end_conversation": True}),
    )
    with connect(client) as ws:
        ws.send_json(START)
        for _ in range(3):
            ws.receive()
        say(ws, "dzięki")
        ws.receive_json()  # transcript
        assert ws.receive_json() == {"type": "filler", "text": filler}
        # Stub TTS = UTF-8; packer wyrównuje do PCM16 (nieparzysty ostatni bajt odpada).
        filler_pcm = filler.encode()
        assert ws.receive_bytes() == filler_pcm[: len(filler_pcm) - len(filler_pcm) % 2]
        ws.receive_json()
        ws.receive_bytes()
        assert ws.receive_json()["end_conversation"] is True
        with pytest.raises(WebSocketDisconnect) as closed:
            ws.receive_json()
    assert closed.value.code == 1000


@pytest.mark.parametrize(
    ("origin", "cookie"),
    [("https://evil.example", COOKIE), (None, COOKIE), (ORIGIN, None)],
    ids=["foreign-origin", "no-origin", "no-session-cookie"],
)
def test_handshake_without_trusted_origin_and_session_is_refused(
    client: TestClient, bot: FakeBotCore, origin: str | None, cookie: str | None
) -> None:
    with pytest.raises(WebSocketDisconnect) as refused, connect(client, origin, cookie):
        pass
    assert refused.value.code == 1008
    assert bot.requests == []


@pytest.mark.parametrize("status", [401, 403])
def test_rejected_session_closes_as_unauthenticated(
    client: TestClient, bot: FakeBotCore, status: int
) -> None:
    bot.create_status = status
    with connect(client) as ws:
        ws.send_json(START)
        assert ws.receive_json() == {"type": "error", "code": "unauthenticated"}
        with pytest.raises(WebSocketDisconnect) as closed:
            ws.receive_json()
    assert closed.value.code == 1008


def test_call_uses_account_voice_and_profile_from_bot_core(
    client: TestClient, bot: FakeBotCore, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F3: gateway nie zgaduje głosu — bierze voice_id/tempo/profil z bot-core."""
    import voice_gateway.app as gateway_app
    from voice_gateway.speech import StubTts

    built: list[dict[str, Any]] = []

    def fake_build_tts(_cfg: Settings, **kwargs: Any) -> StubTts:
        built.append(kwargs)
        return StubTts()

    monkeypatch.setattr(gateway_app, "build_tts", fake_build_tts)
    with connect(client) as ws:
        ws.send_json(START)  # bez profile_id → profil zapisany na koncie
        ready = ws.receive_json()
        assert ready["type"] == "ready" and ready["conversation_id"] == "c1"
        assert ready["max_call_s"] == 180.0
    assert built == [{"elevenlabs_voice_id": "voice_from_account", "speech_rate": 1.25}]
    create = next(r for r in bot.requests if r.url.path == "/v1/conversations")
    assert json.loads(create.content)["profile_id"] == "prof_account"


def test_explicit_profile_choice_is_forwarded_to_bot_core(
    client: TestClient, bot: FakeBotCore
) -> None:
    with connect(client) as ws:
        ws.send_json({**START, "profile_id": "prof_casual"})
        ready = ws.receive_json()
        assert ready["type"] == "ready" and ready["conversation_id"] == "c1"
    voice = next(r for r in bot.requests if r.url.path == "/v1/me/voice-settings/effective")
    assert voice.url.params["profile_id"] == "prof_casual"
    create = next(r for r in bot.requests if r.url.path == "/v1/conversations")
    assert json.loads(create.content)["profile_id"] == "prof_casual"


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (401, "unauthenticated"),
        (404, "conversation_unavailable"),  # nieznany profile_id
        (500, "bot_core_unavailable"),
    ],
)
def test_voice_settings_failure_stops_call_before_conversation(
    client: TestClient, bot: FakeBotCore, status: int, code: str
) -> None:
    bot.voice_status = status
    with connect(client) as ws:
        ws.send_json({**START, "profile_id": "gone"})
        assert ws.receive_json() == {"type": "error", "code": code}
    assert not any(r.url.path == "/v1/conversations" for r in bot.requests)


def test_bad_start_message_is_refused_before_calling_bot_core(
    client: TestClient, bot: FakeBotCore
) -> None:
    with connect(client) as ws:
        ws.send_text("not json")
        assert ws.receive_json() == {"type": "error", "code": "invalid_start"}
    assert bot.requests == []


@pytest.mark.parametrize("frame", [b"x" * 17, b"x" * 12], ids=["frame-over", "utterance-over"])
def test_oversized_audio_closes_session(client: TestClient, frame: bytes) -> None:
    with connect(client) as ws:
        ws.send_json(START)
        for _ in range(3):
            ws.receive()
        for _ in range(3):
            ws.send_bytes(frame)
        assert ws.receive_json() == {"type": "error", "code": "audio_too_large"}
        with pytest.raises(WebSocketDisconnect) as closed:
            ws.receive_json()
    assert closed.value.code == 1009


def test_silence_is_reported_without_calling_bot_core_turn(
    client: TestClient, bot: FakeBotCore
) -> None:
    with connect(client) as ws:
        ws.send_json(START)
        for _ in range(3):
            ws.receive()
        ws.send_json({"type": "end_of_speech"})
        assert ws.receive_json() == {"type": "error", "code": "empty_utterance"}
    api = [r.url.path for r in bot.requests if not r.url.path.endswith("/recording")]
    assert api == ["/v1/me/voice-settings/effective", "/v1/conversations"]  # bez tury


def test_vad_ends_turn_without_end_of_speech_signal(bot: FakeBotCore) -> None:
    """D-96: domyślny VAD zamyka wypowiedź po ciszy — UI nie musi wysyłać end_of_speech."""
    import struct

    http = httpx.AsyncClient(transport=httpx.MockTransport(bot), base_url="http://bot-core")
    app = create_app(
        Settings(
            _env_file=None,
            utterance_end="vad",
            vad_silence_ms=100,
            vad_energy_threshold=500,
            max_frame_bytes=64 * 1024,
            max_utterance_bytes=2 * 1024 * 1024,
        ),
        http=http,
    )
    speech = struct.pack(f"<{80}h", *([2000, -2000] * 40))
    silence = struct.pack(f"<{1600}h", *([0] * 1600))  # 100 ms @ 16 kHz
    with TestClient(app) as client, connect(client) as ws:
        ws.send_json(START)
        for _ in range(3):
            ws.receive()
        ws.send_bytes(speech)
        ws.send_bytes(silence)  # 100 ms → 5×20 ms frames ciszy po mowie
        assert ws.receive_json()["type"] == "transcript"
        assert ws.receive_json()["type"] == "sentence"
        ws.receive_bytes()
        assert ws.receive_json()["type"] == "sentence"
        ws.receive_bytes()
        assert ws.receive_json()["type"] == "final"
    assert any(r.url.path.endswith("/turns") for r in bot.requests)


def test_vad_short_pause_does_not_start_turn(bot: FakeBotCore) -> None:
    """Krótka pauza < vad_silence_ms nie kończy wypowiedzi (brak fałszywego końca)."""
    import struct

    http = httpx.AsyncClient(transport=httpx.MockTransport(bot), base_url="http://bot-core")
    app = create_app(
        Settings(
            _env_file=None,
            utterance_end="vad",
            vad_silence_ms=600,
            vad_energy_threshold=500,
            max_frame_bytes=64 * 1024,
            max_utterance_bytes=2 * 1024 * 1024,
        ),
        http=http,
    )
    speech = struct.pack(f"<{80}h", *([2000, -2000] * 40))
    short_silence = struct.pack(f"<{3200}h", *([0] * 3200))  # 200 ms @ 16 kHz
    with TestClient(app) as client, connect(client) as ws:
        ws.send_json(START)
        for _ in range(3):
            ws.receive()
        ws.send_bytes(speech)
        ws.send_bytes(short_silence)
        ws.send_bytes(speech)
        # Brak transcriptu bez dalszej długiej ciszy / end_of_speech.
        assert not any(r.url.path.endswith("/turns") for r in bot.requests)
        ws.send_json({"type": "end"})


def test_turn_without_final_is_reported_as_failure_not_success(
    client: TestClient, bot: FakeBotCore
) -> None:
    bot.turn_body = sse(("sentence", {"text": "Urwane"}))
    with connect(client) as ws:
        ws.send_json(START)
        for _ in range(3):
            ws.receive()
        say(ws, "cześć")
        ws.receive_json()  # transcript
        ws.receive_json()
        ws.receive_bytes()
        assert ws.receive_json() == {"type": "error", "code": "bot_core_unavailable"}
        with pytest.raises(WebSocketDisconnect) as closed:
            ws.receive_json()
    assert closed.value.code == 1011


def test_gateway_streams_provider_audio_and_commits_stt_before_bot_turn(bot: FakeBotCore) -> None:
    import asyncio
    from unittest.mock import patch

    from voice_gateway.speech import ElevenLabsStt, ElevenLabsTts

    class Socket:
        def __init__(self) -> None:
            self.committed = asyncio.Event()
            self.audio = bytearray()
            self.closed = False

        async def send(self, raw: str) -> None:
            import base64

            message = json.loads(raw)
            self.audio.extend(base64.b64decode(message["audio_base_64"]))
            if message.get("commit"):
                self.committed.set()

        async def recv(self) -> str:
            await self.committed.wait()
            return json.dumps({"message_type": "committed_transcript", "text": "Zablokuj kartę"})

        async def close(self) -> None:
            self.closed = True

    sockets = []

    async def connect_provider(*args: Any, **kwargs: Any) -> Any:
        socket = Socket()
        sockets.append(socket)
        return socket

    class Audio(httpx.AsyncByteStream):
        async def __aiter__(self) -> Any:
            yield b"\x01\x00"
            yield b"\x02\x00"

    speech_http = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _: httpx.Response(200, stream=Audio()))
    )
    bot_http = httpx.AsyncClient(transport=httpx.MockTransport(bot), base_url="http://bot-core")
    app = create_app(
        Settings(_env_file=None),
        http=bot_http,
        stt=ElevenLabsStt("synthetic", 1),
        tts=ElevenLabsTts("synthetic", "voice", 1, http=speech_http),
    )
    with (
        patch("voice_gateway.speech.connect", connect_provider),
        TestClient(app) as client,
        connect(client) as ws,
    ):
        ws.send_json(START)
        ws.receive_json()
        assert ws.receive_json()["type"] == "sentence"
        # Dwa kawałki HTTP po 2 B → jedna ramka PCM po przepakowaniu (reszta < 100 ms).
        assert ws.receive_bytes() == b"\x01\x00\x02\x00"
        ws.send_bytes(b"\x00\x00" * 1600)
        ws.send_json({"type": "end_of_speech"})
        assert ws.receive_json() == {
            "type": "transcript",
            "text": "Zablokuj kartę",
            "confidence": None,
        }
        for _ in range(2):
            assert ws.receive_json()["type"] == "sentence"
            assert ws.receive_bytes() == b"\x01\x00\x02\x00"
        assert ws.receive_json()["type"] == "final"
        ws.send_json({"type": "end"})
    assert sockets[0].closed and len(sockets[0].audio) == 3200
    turn = next(r for r in bot.requests if r.url.path.endswith("/turns"))
    assert json.loads(turn.content)["text"] == "Zablokuj kartę"


def test_gateway_reports_speech_failure_without_provider_details(
    bot: FakeBotCore, caplog: pytest.LogCaptureFixture
) -> None:
    from voice_gateway.speech import ElevenLabsTts

    def fail(_: httpx.Request) -> httpx.Response:
        raise httpx.ReadError("PRIVATE synthetic-key")

    speech_http = httpx.AsyncClient(transport=httpx.MockTransport(fail))
    bot_http = httpx.AsyncClient(transport=httpx.MockTransport(bot), base_url="http://bot-core")
    app = create_app(
        Settings(_env_file=None),
        http=bot_http,
        tts=ElevenLabsTts("synthetic-key", "voice", 1, http=speech_http),
    )
    with TestClient(app) as client, connect(client) as ws:
        ws.send_json(START)
        ws.receive_json()
        ws.receive_json()
        err = ws.receive_json()
        assert err["type"] == "error"
        assert err["code"].startswith("tts_stream:")
        assert "PRIVATE" not in err["code"] and "synthetic-key" not in err["code"]
        with pytest.raises(WebSocketDisconnect) as closed:
            ws.receive_json()
        assert closed.value.code == 1011
    assert "reason=" in caplog.text
    assert "PRIVATE" not in caplog.text and "synthetic-key" not in caplog.text


def test_call_time_limit_finishes_with_goodbye_and_normal_close(
    bot: FakeBotCore,
) -> None:
    """Po VOICE_GATEWAY_MAX_CALL_S: pożegnanie + final call_limit, bez ucięcia mid-sentence."""
    import time

    http = httpx.AsyncClient(transport=httpx.MockTransport(bot), base_url="http://bot-core")
    app = create_app(
        Settings(
            _env_file=None,
            service_token=SecretStr("test-gateway"),
            max_call_s=0.05,
            utterance_end="signal",
        ),
        http=http,
    )
    with TestClient(app) as client, connect(client) as ws:
        ws.send_json(START)
        ready = ws.receive_json()
        assert ready == {"type": "ready", "conversation_id": "c1", "max_call_s": 0.05}
        assert ws.receive_json()["type"] == "sentence"  # greeting
        ws.receive_bytes()
        time.sleep(0.08)
        # Brak wypowiedzi — po limicie gateway sam żegna.
        bye = ws.receive_json()
        assert bye == {
            "type": "sentence",
            "text": "Minął limit czasu rozmowy. Dziękuję za rozmowę. Do usłyszenia.",
        }
        assert isinstance(ws.receive_bytes(), (bytes, bytearray))
        final = ws.receive_json()
        assert final["type"] == "final"
        assert final["intent"] == "call_limit"
        assert final["end_conversation"] is True
        with pytest.raises(WebSocketDisconnect) as closed:
            ws.receive_json()
        assert closed.value.code == 1000


def test_transport_debug_does_not_log_private_frames_or_headers(
    caplog: pytest.LogCaptureFixture,
) -> None:
    import logging

    from websockets.frames import Frame, Opcode
    from websockets.protocol import OPEN, SERVER, Protocol

    create_app(Settings(_env_file=None))
    with caplog.at_level(logging.DEBUG):
        wire = Protocol(SERVER, state=OPEN, logger=logging.getLogger("uvicorn.error"))
        wire.send_frame(Frame(Opcode.TEXT, b'{"text":"PRIVATE transcript"}'))
        for name in (
            "uvicorn.error",
            "uvicorn.asgi",
            "websockets.server",
            "httpcore.http11",
            "httpcore.http2",
            "httpcore.connection",
            "httpcore.proxy",
            "httpcore.socks",
        ):
            logging.getLogger(name).debug("PRIVATE audio transcript Cookie: synthetic-key")
            logging.getLogger(name).warning("technical transport warning")
    assert "PRIVATE" not in caplog.text and "synthetic-key" not in caplog.text
    assert "technical transport warning" in caplog.text


def _slow_turn_client(bot: FakeBotCore, *, delay_s: float, **settings: Any) -> TestClient:
    """Bot-core odpowiada dopiero po `delay_s` (limit rozmowy upływa w trakcie tury)."""
    import time

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/turns"):
            time.sleep(delay_s)
        return bot(request)

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://bot-core")
    app = create_app(
        Settings(
            _env_file=None,
            service_token=SecretStr("test-gateway"),
            utterance_end="signal",
            **settings,
        ),
        http=http,
    )
    return TestClient(app)


def _drain_json_types(ws: Any) -> list[dict[str, Any]]:
    """Zbiera komunikaty tekstowe do zamknięcia; audio pomija."""
    messages: list[dict[str, Any]] = []
    while True:
        try:
            message = ws.receive()
        except WebSocketDisconnect:
            return messages
        if message.get("text"):
            messages.append(json.loads(message["text"]))
        if message["type"] == "websocket.close":
            return messages


def test_call_limit_during_answer_lets_the_answer_finish_then_says_time_is_up(
    bot: FakeBotCore,
) -> None:
    """Limit w trakcie odpowiedzi: obie części padają, potem pożegnanie z info o limicie."""
    with (
        _slow_turn_client(bot, delay_s=0.2, max_call_s=0.1, call_grace_s=5) as client,
        connect(client) as ws,
    ):
        ws.send_json(START)
        for _ in range(3):
            ws.receive()  # ready, greeting + audio
        say(ws, "ile kosztuje przelew")
        messages = _drain_json_types(ws)
    sentences = [m["text"] for m in messages if m["type"] == "sentence"]
    assert sentences == [
        "Blokuję kartę.",
        "Czy potwierdzasz?",
        "Minął limit czasu rozmowy. Dziękuję za rozmowę. Do usłyszenia.",
    ]
    assert messages[-1]["intent"] == "call_limit"


def test_call_limit_grace_is_bounded_so_a_stuck_answer_cannot_extend_the_call(
    bot: FakeBotCore,
) -> None:
    with (
        _slow_turn_client(bot, delay_s=0.2, max_call_s=0.1, call_grace_s=0) as client,
        connect(client) as ws,
    ):
        ws.send_json(START)
        for _ in range(3):
            ws.receive()
        say(ws, "ile kosztuje przelew")
        messages = _drain_json_types(ws)
    sentences = [m["text"] for m in messages if m["type"] == "sentence"]
    assert sentences[0] == "Blokuję kartę."
    assert "Czy potwierdzasz?" not in sentences
    assert sentences[-1].startswith("Minął limit czasu rozmowy.")


# P1: do STT idzie tylko wypowiedź; limit 30 s nie kończy rozmowy błędem.
SECOND = 16000 * 2
QUIET = b"\x00\x00" * 1600  # 100 ms
LOUD = struct.pack("<h", 2000) * 1600


class LimitedStt:
    """Jak ElevenLabs: odrzuca wypowiedź dłuższą niż 30 s."""

    def __init__(self) -> None:
        self.utterances: list[int] = []

    @asynccontextmanager
    async def open(self) -> AsyncIterator["LimitedStt._Stream"]:
        yield LimitedStt._Stream(self)

    class _Stream:
        def __init__(self, owner: "LimitedStt") -> None:
            self.owner = owner
            self.size = 0

        async def send(self, audio: bytes) -> None:
            self.size += len(audio)
            if self.size > STT_MAX_AUDIO_BYTES:
                raise SpeechError("stt_too_long")

        async def finish(self) -> Transcript:
            self.owner.utterances.append(self.size)
            return Transcript("Jak zmienić hasło?", 0.9)


def first_transcript(frames: list[bytes]) -> tuple[dict[str, object], LimitedStt]:
    stt = LimitedStt()
    app = create_app(
        Settings(
            _env_file=None,
            stt_backend="stub",
            tts_backend="stub",
            utterance_end="vad",
        ),
        stt=stt,
        tts=StubTts(),
        http=httpx.AsyncClient(
            transport=httpx.MockTransport(FakeBotCore()), base_url="http://bot-core"
        ),
    )
    with (
        TestClient(app) as client,
        client.websocket_connect(
            "/v1/voice/ws", headers={"origin": ORIGIN, "cookie": COOKIE}
        ) as ws,
    ):
        ws.send_json(START)
        assert ws.receive_json()["type"] == "ready"
        assert ws.receive_json()["type"] == "sentence"
        ws.receive_bytes()
        for frame in frames:
            ws.send_bytes(frame)
        message = json.loads(ws.receive_text())
    return message, stt


def test_long_silence_before_speech_is_not_part_of_the_utterance() -> None:
    silence = [QUIET] * 700  # 70 s: odtwarzanie długiej odpowiedzi i namysł
    message, stt = first_transcript([*silence, *[LOUD] * 10, *[QUIET] * 7])

    assert message["type"] == "transcript"
    [size] = stt.utterances
    assert SECOND <= size <= PREROLL_BYTES + 2 * SECOND


def test_noise_that_never_goes_quiet_is_closed_at_the_limit() -> None:
    message, stt = first_transcript([LOUD] * 320)  # 32 s bez ciszy

    assert message["type"] == "transcript"
    assert stt.utterances == [STT_MAX_AUDIO_BYTES]


def test_tts_first_audio_and_first_sentence_times_are_reported_for_the_turn(
    client: TestClient, bot: FakeBotCore
) -> None:
    with connect(client) as ws:
        ws.send_json({"type": "start", "csrf_token": "t"})
        while ws.receive_json()["type"] != "sentence":
            pass
        ws.receive_bytes()
        say(ws, "zastrzeż kartę")
        while True:
            message = ws.receive()
            if message.get("text") and json.loads(message["text"])["type"] == "final":
                final = json.loads(message["text"])
                break
        ws.send_json({"type": "end"})
    assert final["latency_ms"]["tts_first_audio_ms"] >= 0
    assert final["latency_ms"]["tts_first_sentence_ms"] >= 0
    turn = next(r for r in bot.requests if r.url.path.endswith("/turns"))
    report = next(r for r in bot.requests if r.url.path.endswith("/turn-latency"))
    body = json.loads(report.content)
    assert body["request_id"] == turn.headers["x-request-id"]
    assert {"tts_ms", "tts_first_audio_ms", "tts_first_sentence_ms"} <= set(body)
