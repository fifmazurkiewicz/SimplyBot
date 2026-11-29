"""SH-09 / R-09: awaria mock-banku trafia do Sentry bez treści (przechwycony transport)."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import sentry_sdk
from fastapi.testclient import TestClient
from mock_bank.config import Settings
from mock_bank.main import create_app
from sentry_sdk.transport import Transport

SECRETS = ("4929 1234 5678 9010", "44051401359", "jan.kowalski@example.com", "SYNTHETIC-SECRET")


class _Capture(Transport):
    sent: list[Any] = []

    def capture_envelope(self, envelope: Any) -> None:
        _Capture.sent.append(envelope)


@pytest.fixture()
def sent() -> Iterator[list[Any]]:
    _Capture.sent = []
    yield _Capture.sent
    sentry_sdk.get_client().close()
    sentry_sdk.get_global_scope().set_client(None)


def test_disabled_without_dsn(tmp_path: Path) -> None:
    settings = Settings(_env_file=None, database_path=str(tmp_path / "b.sqlite"))
    with TestClient(create_app(settings)) as client:
        assert client.get("/health").status_code == 200
    assert sentry_sdk.get_client().dsn is None


def test_unexpected_error_event_has_no_pii(tmp_path: Path, sent: list[Any]) -> None:
    settings = Settings(
        _env_file=None,
        database_path=str(tmp_path / "b.sqlite"),
        sentry_dsn="https://publickey@o0.ingest.example.invalid/1",
        environment="test",
    )
    app = create_app(settings)
    sentry_sdk.get_client().transport = _Capture()

    @app.post("/boom")
    def boom() -> None:
        raise ValueError(" ".join(SECRETS))

    client = TestClient(app, raise_server_exceptions=False)
    response = client.post(
        f"/boom?pan={SECRETS[0]}",
        json={"email": SECRETS[2]},
        headers={"Authorization": f"Bearer {SECRETS[3]}"},
    )
    assert response.status_code == 500
    sentry_sdk.flush()

    assert sent
    payload = json.dumps([i.payload.json for e in sent for i in e.items], default=str)
    for value in SECRETS:
        assert value not in payload
    assert "ValueError" in payload and {i.type for e in sent for i in e.items} == {"event"}
