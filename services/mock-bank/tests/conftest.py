"""Fixtury testowe mock-bank: izolowana baza i nagłówki serwisowe."""

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from mock_bank.config import Settings
from mock_bank.main import create_app


@pytest.fixture()
def settings(tmp_path: Path) -> Settings:
    db_path = tmp_path / "bank.sqlite"
    return Settings(
        _env_file=None,
        token="test-mock-bank-token",
        database_path=str(db_path),
        confirmation_ttl_s=300.0,
    )


@pytest.fixture()
def client(settings: Settings) -> Generator[TestClient, None, None]:
    with TestClient(create_app(settings)) as test_client:
        yield test_client


@pytest.fixture()
def headers() -> dict[str, str]:
    return {
        "Authorization": "Bearer test-mock-bank-token",
        "X-Conversation-Id": "conv-test-001",
        "X-Persona-Id": "pers_lena",
    }
