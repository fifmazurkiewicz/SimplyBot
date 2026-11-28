from fastapi.testclient import TestClient
from mock_bank.main import create_app


def test_health_reports_service_is_up() -> None:
    client = TestClient(create_app())

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "mock-bank"}
