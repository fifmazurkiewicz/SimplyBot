"""Logi bramki głosowej: tylko bot-core (token), nigdy przeglądarka."""

import pytest
from fastapi.testclient import TestClient
from voice_gateway.app import create_app
from voice_gateway.config import Settings


def _client(token: str) -> TestClient:
    return TestClient(create_app(Settings(_env_file=None, service_token=token)))


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"X-Gateway-Token": "wrong"},
        {"X-Gateway-Token": "svc-logs", "Origin": "http://127.0.0.1:5173"},
    ],
)
def test_internal_logs_reject_wrong_token_and_browsers(headers: dict[str, str]) -> None:
    assert _client("svc-logs").get("/internal/logs", headers=headers).status_code == 403


def test_internal_logs_answer_the_service_token() -> None:
    response = _client("svc-logs").get("/internal/logs", headers={"X-Gateway-Token": "svc-logs"})
    assert response.status_code == 200
    assert "items" in response.json()
