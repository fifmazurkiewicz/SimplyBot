from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from .auth_helpers import authed_client, settings

HEADER = "X-Gateway-Token"
VALID = {HEADER: "test-gateway"}


@pytest.mark.parametrize(
    "headers",
    [{}, {HEADER: "wrong"}, {**VALID, "Origin": "null"}, {**VALID, "Sec-Fetch-Mode": "cors"}],
)
def test_voice_requires_gateway_on_each_operation(tmp_path: Path, headers: dict[str, str]) -> None:
    client = authed_client(tmp_path, app_settings=settings(tmp_path, gateway_token=VALID[HEADER]))
    path = "/v1/conversations"
    created = client.post(path, headers=VALID, json={"channel": "voice"})
    assert created.status_code == 201
    owned = f"{path}/{created.json()['conversation_id']}"
    assert client.get("/v1/me/voice-settings/effective", headers=headers).status_code == 403
    assert client.post(path, headers=headers, json={"channel": "voice"}).status_code == 403
    assert client.post(f"{owned}/turns", headers=headers, json={"text": "test"}).status_code == 403
    assert client.put(f"{owned}/recording", headers=headers, content=b"x").status_code == 403
    assert client.post(path, json={"channel": "text"}).status_code == 201


def test_token_alone_cannot_read_account_settings(tmp_path: Path) -> None:
    client = authed_client(tmp_path, app_settings=settings(tmp_path, gateway_token=VALID[HEADER]))
    path = "/v1/me/voice-settings/effective"
    assert client.get(path, headers=VALID).status_code == 200
    assert TestClient(client.app).get(path, headers=VALID).status_code == 401


def test_production_voice_fails_closed_without_secret(tmp_path: Path) -> None:
    from bot_core.main import create_app

    local = authed_client(tmp_path)
    production = create_app(settings(tmp_path, environment="production", gateway_token=""))
    client = TestClient(production, cookies=local.cookies)
    assert client.get("/v1/me/voice-settings/effective").status_code == 403
