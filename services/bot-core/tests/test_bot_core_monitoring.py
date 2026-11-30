"""SH-09 / R-09: zdarzenia Sentry niosą tylko metadane techniczne (transport bez sieci)."""

import asyncio
import json
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
import sentry_sdk
from bot_core.bank_client import HttpBankClient, ToolCallError
from bot_core.config import Settings
from bot_core.main import create_app
from bot_core.monitoring import capture_technical_error, init_monitoring
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sentry_sdk.transport import Transport

DSN = "https://publickey@o0.ingest.example.invalid/1"
# Dane syntetyczne: żadna z tych wartości nie może wyjść w zdarzeniu.
PAN = "4929 1234 5678 9010"
NRB = "61 1090 1014 0000 0712 1981 2874"
PESEL = "44051401359"
EMAIL = "jan.kowalski@example.com"
SECRET = "SYNTHETIC-SECRET-VALUE"  # noqa: S105
UTTERANCE = "zablokuj kartę, mój PIN to 4821 a hasło tajnehaslo"
PII = (PAN, NRB, PESEL, EMAIL, SECRET, UTTERANCE, "4929", "4821", "tajnehaslo", "Kowalski")


class _Capture(Transport):
    sent: list[Any] = []

    def capture_envelope(self, envelope: Any) -> None:
        _Capture.sent.append(envelope)


@pytest.fixture()
def sent() -> Iterator[list[Any]]:
    _Capture.sent = []
    yield _Capture.sent
    sentry_sdk.get_client().close()
    sentry_sdk.get_global_scope().set_client(None)  # wyłącza klienta po teście


def _enable() -> None:
    assert init_monitoring(
        "bot-core", dsn=DSN, environment="test", release="r1", transport=_Capture
    )


def _payload(sent: list[Any]) -> str:
    return json.dumps(
        [item.payload.json for envelope in sent for item in envelope.items], default=str
    )


def test_disabled_without_dsn() -> None:
    assert init_monitoring("bot-core", dsn="", environment="test") is False
    assert sentry_sdk.get_client().dsn is None
    capture_technical_error("turn", RuntimeError("x"))  # nie rzuca, nic nie wysyła


def test_event_from_failing_endpoint_has_no_pii(sent: list[Any]) -> None:
    _enable()
    app = FastAPI()

    @app.post("/boom")
    def boom(body: dict[str, Any]) -> None:
        local_secret = SECRET  # noqa: F841 - zmienna lokalna nie może wyjść
        raise ValueError(f"{UTTERANCE} {PAN} {NRB} {PESEL} {EMAIL} {SECRET}")

    client = TestClient(app, raise_server_exceptions=False)
    response = client.post(
        f"/boom?pesel={PESEL}",
        json={"utterance": UTTERANCE, "pan": PAN, "nrb": NRB, "email": EMAIL},
        headers={"Authorization": f"Bearer {SECRET}", "X-Persona-Id": EMAIL},
    )
    assert response.status_code == 500
    sentry_sdk.flush()

    assert sent, "oczekiwano jednego zdarzenia błędu"
    assert {item.type for envelope in sent for item in envelope.items} == {"event"}
    payload = _payload(sent)
    for value in PII:
        assert value not in payload
    event = sent[0].items[0].payload.json
    assert event["exception"]["values"][0]["type"] == "ValueError"
    assert event["tags"] == {"service": "bot-core"}
    assert event["environment"] == "test"
    assert set(event) <= {
        "event_id", "timestamp", "platform", "level", "release", "environment", "tags", "exception"
    }  # fmt: skip
    for frame in event["exception"]["values"][0]["stacktrace"]["frames"]:
        assert set(frame) == {"module", "function", "lineno", "in_app"}


def test_capture_technical_error_keeps_type_and_stage_not_message(sent: list[Any]) -> None:
    _enable()
    capture_technical_error("openrouter", RuntimeError(f"upstream said {UTTERANCE} {SECRET}"))
    sentry_sdk.flush()
    payload = _payload(sent)
    assert "RuntimeError" in payload
    assert '"stage": "openrouter"' in payload
    for value in PII:
        assert value not in payload


def test_mock_bank_outage_is_reported_without_content(sent: list[Any]) -> None:
    _enable()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/down"):
            raise httpx.ConnectError(f"cannot reach {PAN}")
        return httpx.Response(503, json={"detail": f"{UTTERANCE} {NRB}"})

    async def call() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            bank = HttpBankClient(http, base_url="http://bank.test", token="t", timeout_s=1.0)
            with pytest.raises(ToolCallError):
                await bank.call_tool("list_cards", conversation_id="c", persona_id=EMAIL)

    asyncio.run(call())
    sentry_sdk.flush()

    payload = _payload(sent)
    assert '"stage": "mock_bank"' in payload and "ToolCallError" in payload
    for value in PII:
        assert value not in payload


def test_business_4xx_from_mock_bank_is_not_reported(sent: list[Any]) -> None:
    _enable()

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"error": {"code": "not_owner"}})

    async def call() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            bank = HttpBankClient(http, base_url="http://bank.test", token="t", timeout_s=1.0)
            with pytest.raises(ToolCallError):
                await bank.call_tool("list_cards", conversation_id="c", persona_id="p")

    asyncio.run(call())
    sentry_sdk.flush()
    assert sent == []


def test_create_app_stays_quiet_without_dsn() -> None:
    settings = Settings(_env_file=None, environment="test", knowledge_client="fake")
    app = create_app(settings)
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
    assert sentry_sdk.get_client().dsn is None
