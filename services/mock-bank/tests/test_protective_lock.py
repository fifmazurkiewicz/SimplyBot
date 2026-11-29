"""Narzędzie złożone protective_lock (A-26, A-27): atomowe blokady ochronne."""

import sqlite3
import time
from typing import Any

from fastapi.testclient import TestClient
from mock_bank.config import Settings


def _call(client: TestClient, headers: dict[str, str], path: str, body: dict[str, Any]) -> Any:
    return client.post(f"/v1/tools/{path}", json=body, headers=headers).json()


def _statuses(client: TestClient, headers: dict[str, str]) -> dict[str, str]:
    cards = _call(client, headers, "list_cards", {})["data"]["cards"]
    return {c["card_ref"]: c["status"] for c in cards}


def test_fraud_report_prepare_lists_cards_and_access_lock(
    client: TestClient, headers: dict[str, str]
) -> None:
    prep = _call(client, headers, "protective_lock/prepare", {"reason": "fraud_report"})

    assert prep["data"]["effect"] == {
        "action": "protective_lock",
        "reason": "fraud_report",
        "lock_access": True,
        "cards": [
            {"card_type": "debit", "last4": "4321"},
            {"card_type": "credit", "last4": "8765"},
        ],
    }


def test_fraud_report_commit_blocks_all_cards_and_locks_access_together(
    client: TestClient, headers: dict[str, str]
) -> None:
    cid = _call(client, headers, "protective_lock/prepare", {"reason": "fraud_report"})["data"][
        "confirmation_id"
    ]

    done = _call(client, headers, "protective_lock/commit", {"confirmation_id": cid})

    assert done["data"] == {
        "reason": "fraud_report",
        "cards_blocked": [
            {"card_ref": "c_k7f3a", "status": "temp_blocked"},
            {"card_ref": "c_k19bd", "status": "temp_blocked"},
        ],
        "access": "locked",
    }
    assert set(_statuses(client, headers).values()) == {"temp_blocked"}
    assert _call(client, headers, "get_access_status", {})["data"]["status"] == "locked"


def test_fraud_report_leaves_other_personas_untouched(
    client: TestClient, headers: dict[str, str]
) -> None:
    cid = _call(client, headers, "protective_lock/prepare", {"reason": "fraud_report"})["data"][
        "confirmation_id"
    ]
    _call(client, headers, "protective_lock/commit", {"confirmation_id": cid})

    marek = {**headers, "X-Persona-Id": "pers_marek"}
    assert _statuses(client, marek) == {"c_m0012": "active"}
    assert _call(client, marek, "get_access_status", {})["data"]["status"] == "active"


def test_fraud_report_skips_already_blocked_cards(
    client: TestClient, headers: dict[str, str]
) -> None:
    block = _call(
        client, headers, "block_card/prepare", {"card_ref": "c_k7f3a", "mode": "permanent"}
    )
    _call(
        client, headers, "block_card/commit", {"confirmation_id": block["data"]["confirmation_id"]}
    )

    prep = _call(client, headers, "protective_lock/prepare", {"reason": "fraud_report"})
    assert prep["data"]["effect"]["cards"] == [{"card_type": "credit", "last4": "8765"}]
    _call(
        client,
        headers,
        "protective_lock/commit",
        {"confirmation_id": prep["data"]["confirmation_id"]},
    )

    assert _statuses(client, headers) == {"c_k7f3a": "blocked", "c_k19bd": "temp_blocked"}


def test_fraud_report_invalid_state_when_nothing_to_lock(
    client: TestClient, headers: dict[str, str]
) -> None:
    cid = _call(client, headers, "protective_lock/prepare", {"reason": "fraud_report"})["data"][
        "confirmation_id"
    ]
    _call(client, headers, "protective_lock/commit", {"confirmation_id": cid})

    again = _call(client, headers, "protective_lock/prepare", {"reason": "fraud_report"})

    assert again == {"ok": False, "error": {"code": "invalid_state"}}


def test_commit_is_atomic_when_state_changed_after_prepare(
    client: TestClient, headers: dict[str, str]
) -> None:
    cid = _call(client, headers, "protective_lock/prepare", {"reason": "fraud_report"})["data"][
        "confirmation_id"
    ]
    # Między prepare a commit jedna z kart zostaje zastrzeżona innym kanałem.
    other = _call(
        client, headers, "block_card/prepare", {"card_ref": "c_k19bd", "mode": "permanent"}
    )
    _call(
        client, headers, "block_card/commit", {"confirmation_id": other["data"]["confirmation_id"]}
    )

    done = _call(client, headers, "protective_lock/commit", {"confirmation_id": cid})

    assert done == {"ok": False, "error": {"code": "invalid_state"}}
    assert _statuses(client, headers) == {"c_k7f3a": "active", "c_k19bd": "blocked"}
    assert _call(client, headers, "get_access_status", {})["data"]["status"] == "active"


def test_suspicious_transaction_blocks_card_and_files_dispute(
    client: TestClient, headers: dict[str, str]
) -> None:
    prep = _call(
        client,
        headers,
        "protective_lock/prepare",
        {"reason": "suspicious_transaction", "transaction_ref": "t_l01", "card_ref": "c_k7f3a"},
    )
    assert prep["data"]["effect"]["transaction"] == {
        "booked_on": "2026-11-27",
        "amount_minor": -24900,
        "currency": "PLN",
        "counterparty": "Sklep internetowy Zorza",
    }
    assert prep["data"]["effect"]["lock_access"] is False

    done = _call(
        client,
        headers,
        "protective_lock/commit",
        {"confirmation_id": prep["data"]["confirmation_id"]},
    )

    data = done["data"]
    assert data["cards_blocked"] == [{"card_ref": "c_k7f3a", "status": "temp_blocked"}]
    assert data["access"] == "unchanged"
    assert data["dispute_ref"].startswith("d_") and data["response_due"]
    assert _statuses(client, headers) == {"c_k7f3a": "temp_blocked", "c_k19bd": "active"}


def test_suspicious_transaction_without_card_only_files_dispute(
    client: TestClient, headers: dict[str, str]
) -> None:
    prep = _call(
        client,
        headers,
        "protective_lock/prepare",
        {"reason": "suspicious_transaction", "transaction_ref": "t_l02"},
    )
    done = _call(
        client,
        headers,
        "protective_lock/commit",
        {"confirmation_id": prep["data"]["confirmation_id"]},
    )

    assert done["data"]["cards_blocked"] == []
    assert "dispute_ref" in done["data"]


def test_suspicious_transaction_not_owner_for_foreign_transaction_or_card(
    client: TestClient, headers: dict[str, str]
) -> None:
    foreign_tx = _call(
        client,
        headers,
        "protective_lock/prepare",
        {"reason": "suspicious_transaction", "transaction_ref": "t_m01"},
    )
    foreign_card = _call(
        client,
        headers,
        "protective_lock/prepare",
        {"reason": "suspicious_transaction", "transaction_ref": "t_l01", "card_ref": "c_m0012"},
    )

    assert foreign_tx == {"ok": False, "error": {"code": "not_owner"}}
    assert foreign_card == {"ok": False, "error": {"code": "not_owner"}}


def test_suspicious_transaction_requires_transaction_and_known_refs(
    client: TestClient, headers: dict[str, str]
) -> None:
    missing = _call(
        client, headers, "protective_lock/prepare", {"reason": "suspicious_transaction"}
    )
    unknown = _call(
        client,
        headers,
        "protective_lock/prepare",
        {"reason": "suspicious_transaction", "transaction_ref": "t_nope"},
    )

    assert missing == {"ok": False, "error": {"code": "invalid_request"}}
    assert unknown == {"ok": False, "error": {"code": "not_found"}}


def test_suspicious_transaction_cannot_be_reported_twice(
    client: TestClient, headers: dict[str, str]
) -> None:
    body = {"reason": "suspicious_transaction", "transaction_ref": "t_l01"}
    cid = _call(client, headers, "protective_lock/prepare", body)["data"]["confirmation_id"]
    _call(client, headers, "protective_lock/commit", {"confirmation_id": cid})

    again = _call(client, headers, "protective_lock/prepare", body)

    assert again == {"ok": False, "error": {"code": "invalid_state"}}


def test_commit_is_idempotent_and_creates_one_dispute(
    client: TestClient, headers: dict[str, str], settings: Settings
) -> None:
    cid = _call(
        client,
        headers,
        "protective_lock/prepare",
        {"reason": "suspicious_transaction", "transaction_ref": "t_l01", "card_ref": "c_k7f3a"},
    )["data"]["confirmation_id"]

    first = _call(client, headers, "protective_lock/commit", {"confirmation_id": cid})
    second = _call(client, headers, "protective_lock/commit", {"confirmation_id": cid})

    assert first == second
    with sqlite3.connect(settings.database_path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM disputes").fetchone()[0] == 1


def test_commit_expired_changes_nothing(
    short_ttl_client: TestClient, headers: dict[str, str]
) -> None:
    cid = _call(short_ttl_client, headers, "protective_lock/prepare", {"reason": "fraud_report"})[
        "data"
    ]["confirmation_id"]
    time.sleep(0.05)

    done = _call(short_ttl_client, headers, "protective_lock/commit", {"confirmation_id": cid})

    assert done == {"ok": False, "error": {"code": "confirmation_expired"}}
    assert set(_statuses(short_ttl_client, headers).values()) == {"active"}
    assert _call(short_ttl_client, headers, "get_access_status", {})["data"]["status"] == "active"
