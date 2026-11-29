"""Wspólny kontrakt prepare/commit: potwierdzenie przypisane do narzędzia i rozmowy."""

from typing import Any

from fastapi.testclient import TestClient


def _call(client: TestClient, headers: dict[str, str], path: str, body: dict[str, Any]) -> Any:
    return client.post(f"/v1/tools/{path}", json=body, headers=headers).json()


def test_confirmation_cannot_be_committed_through_another_tool(
    client: TestClient, headers: dict[str, str]
) -> None:
    cid = _call(
        client, headers, "block_card/prepare", {"card_ref": "c_k7f3a", "mode": "permanent"}
    )["data"]["confirmation_id"]

    wrong = _call(client, headers, "protective_lock/commit", {"confirmation_id": cid})

    assert wrong == {"ok": False, "error": {"code": "not_found"}}
    cards = _call(client, headers, "list_cards", {})["data"]["cards"]
    assert {c["status"] for c in cards} == {"active"}


def test_confirmation_cannot_be_committed_from_another_conversation(
    client: TestClient, headers: dict[str, str]
) -> None:
    cid = _call(client, headers, "protective_lock/prepare", {"reason": "fraud_report"})["data"][
        "confirmation_id"
    ]

    other = _call(
        client,
        {**headers, "X-Conversation-Id": "conv-other"},
        "protective_lock/commit",
        {"confirmation_id": cid},
    )

    assert other == {"ok": False, "error": {"code": "not_owner"}}


def test_get_confirmation_shows_result_of_new_tool(
    client: TestClient, headers: dict[str, str]
) -> None:
    cid = _call(client, headers, "send_password_reset/prepare", {"channel": "email"})["data"][
        "confirmation_id"
    ]
    _call(client, headers, "send_password_reset/commit", {"confirmation_id": cid})

    view = client.get(f"/v1/confirmations/{cid}", headers=headers).json()["data"]

    assert view["status"] == "committed"
    assert view["tool"] == "send_password_reset"
    assert view["result"]["sent"] is True


def test_prepare_and_commit_are_audited_per_tool(
    client: TestClient, headers: dict[str, str]
) -> None:
    cid = _call(client, headers, "protective_lock/prepare", {"reason": "fraud_report"})["data"][
        "confirmation_id"
    ]
    _call(client, headers, "protective_lock/commit", {"confirmation_id": cid})

    entries = client.get("/v1/audit", headers=headers).json()["data"]["entries"]

    assert [(e["tool"], e["phase"], e["outcome"]) for e in entries] == [
        ("protective_lock", "prepare", "ok"),
        ("protective_lock", "commit", "ok"),
    ]


def test_tools_require_service_token(client: TestClient) -> None:
    response = client.post(
        "/v1/tools/list_accounts", json={}, headers={"X-Persona-Id": "pers_lena"}
    )

    assert response.status_code == 401
