"""Narzędzie block_card: prepare/commit (A-01, A-02, ADR 0001 §4)."""

from typing import Any, cast

from fastapi.testclient import TestClient


def _prepare(
    client: TestClient,
    headers: dict[str, str],
    *,
    card_ref: str = "c_k7f3a",
    mode: str = "permanent",
) -> dict[str, Any]:
    response = client.post(
        "/v1/tools/block_card/prepare",
        json={"card_ref": card_ref, "mode": mode},
        headers=headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    data = body["data"]
    assert isinstance(data, dict)
    return cast(dict[str, Any], data)


def test_block_card_prepare_returns_confirmation_and_effect(
    client: TestClient,
    headers: dict[str, str],
) -> None:
    data = _prepare(client, headers)

    assert "confirmation_id" in data
    assert data["effect"] == {
        "action": "block_card",
        "mode": "permanent",
        "card": {"card_type": "debit", "last4": "4321"},
    }


def test_block_card_commit_blocks_card(client: TestClient, headers: dict[str, str]) -> None:
    confirmation_id = _prepare(client, headers)["confirmation_id"]

    commit = client.post(
        "/v1/tools/block_card/commit",
        json={"confirmation_id": confirmation_id},
        headers=headers,
    )
    assert commit.status_code == 200
    assert commit.json() == {
        "ok": True,
        "data": {
            "card_ref": "c_k7f3a",
            "status": "blocked",
            "mode": "permanent",
        },
    }

    listed = client.post("/v1/tools/list_cards", json={}, headers=headers).json()
    statuses = {c["card_ref"]: c["status"] for c in listed["data"]["cards"]}
    assert statuses["c_k7f3a"] == "blocked"
    assert statuses["c_k19bd"] == "active"


def test_block_card_temporary_sets_temp_blocked(
    client: TestClient,
    headers: dict[str, str],
) -> None:
    confirmation_id = _prepare(client, headers, mode="temporary")["confirmation_id"]
    client.post(
        "/v1/tools/block_card/commit",
        json={"confirmation_id": confirmation_id},
        headers=headers,
    )

    listed = client.post("/v1/tools/list_cards", json={}, headers=headers).json()
    debit = next(c for c in listed["data"]["cards"] if c["card_ref"] == "c_k7f3a")
    assert debit["status"] == "temp_blocked"


def test_block_card_not_owner_when_card_belongs_to_other_persona(
    client: TestClient,
    headers: dict[str, str],
) -> None:
    response = client.post(
        "/v1/tools/block_card/prepare",
        json={"card_ref": "c_m0012", "mode": "permanent"},
        headers=headers,
    )

    assert response.json() == {"ok": False, "error": {"code": "not_owner"}}


def test_block_card_prepare_unknown_card_ref(client: TestClient, headers: dict[str, str]) -> None:
    response = client.post(
        "/v1/tools/block_card/prepare",
        json={"card_ref": "c_nope", "mode": "permanent"},
        headers=headers,
    )

    assert response.json() == {"ok": False, "error": {"code": "not_found"}}


def test_block_card_commit_is_idempotent(client: TestClient, headers: dict[str, str]) -> None:
    confirmation_id = _prepare(client, headers)["confirmation_id"]
    payload = {"confirmation_id": confirmation_id}
    first = client.post("/v1/tools/block_card/commit", json=payload, headers=headers).json()
    second = client.post("/v1/tools/block_card/commit", json=payload, headers=headers).json()

    assert first == second


def test_block_card_invalid_state_on_already_blocked(
    client: TestClient,
    headers: dict[str, str],
) -> None:
    confirmation_id = _prepare(client, headers)["confirmation_id"]
    client.post(
        "/v1/tools/block_card/commit",
        json={"confirmation_id": confirmation_id},
        headers=headers,
    )

    again = client.post(
        "/v1/tools/block_card/prepare",
        json={"card_ref": "c_k7f3a", "mode": "permanent"},
        headers=headers,
    )
    assert again.json() == {"ok": False, "error": {"code": "invalid_state"}}
