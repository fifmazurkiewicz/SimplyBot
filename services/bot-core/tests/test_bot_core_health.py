from bot_core.config import Settings
from bot_core.main import create_app
from fastapi.testclient import TestClient


def test_health_reports_service_is_up() -> None:
    client = TestClient(
        create_app(Settings(_env_file=None, environment="test", knowledge_client="fake"))
    )

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "bot-core"}
