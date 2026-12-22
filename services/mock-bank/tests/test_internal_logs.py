"""Logi mock-banku są dostępne tylko z tokenem serwisowym."""

from pathlib import Path

from fastapi.testclient import TestClient
from mock_bank.config import Settings
from mock_bank.main import create_app


def test_logs_require_the_service_token_and_carry_correlation_ids(tmp_path: Path) -> None:
    app = create_app(Settings(token="t-logs-test", database_path=str(tmp_path / "bank.sqlite")))
    client = TestClient(app)
    assert client.get("/internal/logs").status_code == 401
    assert client.get("/internal/logs", headers={"Authorization": "Bearer x"}).status_code == 401
    client.get("/nothing", headers={"X-Request-Id": "rid-bank", "X-Conversation-Id": "c-bank"})
    body = client.get(
        "/internal/logs",
        params={"request_id": "rid-bank"},
        headers={"Authorization": "Bearer t-logs-test"},
    ).json()
    assert [(i["conversation_id"], i["status"]) for i in body["items"]] == [("c-bank", 404)]
