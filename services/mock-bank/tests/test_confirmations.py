"""GET /v1/confirmations/{id} i wygasanie potwierdzeń (ADR 0001 §4)."""

from pathlib import Path

from fastapi.testclient import TestClient
from mock_bank.config import Settings
from mock_bank.main import create_app


def test_get_confirmation_pending(client: TestClient, headers: dict[str, str]) -> None:
    prep = client.post(
        "/v1/tools/block_card/prepare",
        json={"card_ref": "c_k7f3a", "mode": "permanent"},
        headers=headers,
    ).json()["data"]
    confirmation_id = prep["confirmation_id"]

    status = client.get(f"/v1/confirmations/{confirmation_id}", headers=headers)

    assert status.status_code == 200
    body = status.json()
    assert body["ok"] is True
    assert body["data"]["status"] == "pending"
    assert body["data"]["tool"] == "block_card"


def test_get_confirmation_after_commit(client: TestClient, headers: dict[str, str]) -> None:
    prep = client.post(
        "/v1/tools/block_card/prepare",
        json={"card_ref": "c_k19bd", "mode": "permanent"},
        headers=headers,
    ).json()["data"]
    confirmation_id = prep["confirmation_id"]
    client.post(
        "/v1/tools/block_card/commit",
        json={"confirmation_id": confirmation_id},
        headers=headers,
    )

    status = client.get(f"/v1/confirmations/{confirmation_id}", headers=headers).json()

    assert status["data"]["status"] == "committed"
    assert status["data"]["result"]["status"] == "blocked"


def test_commit_expired_confirmation_without_prior_commit(
    tmp_path: Path,
    headers: dict[str, str],
) -> None:
    db_path = tmp_path / "bank.sqlite"
    settings = Settings(
        _env_file=None,
        token="test-mock-bank-token",
        database_path=str(db_path),
        confirmation_ttl_s=0.01,
    )
    with TestClient(create_app(settings)) as client:
        prep = client.post(
            "/v1/tools/block_card/prepare",
            json={"card_ref": "c_k7f3a", "mode": "permanent"},
            headers=headers,
        ).json()["data"]
        confirmation_id = prep["confirmation_id"]

        # Po upływie TTL (mock krótki) commit bez wcześniejszego użycia → expired
        import time

        time.sleep(0.05)

        commit = client.post(
            "/v1/tools/block_card/commit",
            json={"confirmation_id": confirmation_id},
            headers=headers,
        )
        assert commit.json() == {"ok": False, "error": {"code": "confirmation_expired"}}


def test_get_confirmation_not_found(client: TestClient, headers: dict[str, str]) -> None:
    response = client.get("/v1/confirmations/conf-does-not-exist", headers=headers)

    assert response.json() == {"ok": False, "error": {"code": "not_found"}}
