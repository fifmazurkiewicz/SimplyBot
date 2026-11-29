from bot_core.main import create_app
from fastapi.testclient import TestClient


def test_health_reports_service_is_up() -> None:
    client = TestClient(create_app())

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "bot-core"}
