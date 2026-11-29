"""Odczyty kont i transakcji (A-10, A-11, A-27)."""

from typing import Any

from fastapi.testclient import TestClient


def _post(client: TestClient, headers: dict[str, str], tool: str, body: dict[str, object]) -> Any:
    return client.post(f"/v1/tools/{tool}", json=body, headers=headers).json()


def test_list_accounts_returns_only_own_accounts_without_full_iban(
    client: TestClient, headers: dict[str, str]
) -> None:
    body = _post(client, headers, "list_accounts", {})

    refs = [a["account_ref"] for a in body["data"]["accounts"]]
    assert refs == ["a_l01", "a_l02"]
    assert all(
        set(a) == {"account_ref", "account_type", "iban_last4", "currency"}
        for a in body["data"]["accounts"]
    )


def test_get_balance_returns_available_and_booked(
    client: TestClient, headers: dict[str, str]
) -> None:
    body = _post(client, headers, "get_balance", {"account_ref": "a_l01"})

    assert body == {
        "ok": True,
        "data": {
            "account_ref": "a_l01",
            "currency": "PLN",
            "available_minor": 482015,
            "booked_minor": 487015,
        },
    }


def test_get_balance_not_owner_and_not_found(client: TestClient, headers: dict[str, str]) -> None:
    assert _post(client, headers, "get_balance", {"account_ref": "a_m01"}) == {
        "ok": False,
        "error": {"code": "not_owner"},
    }
    assert _post(client, headers, "get_balance", {"account_ref": "a_nope"}) == {
        "ok": False,
        "error": {"code": "not_found"},
    }


def test_list_transactions_newest_first_with_limit(
    client: TestClient, headers: dict[str, str]
) -> None:
    body = _post(client, headers, "list_transactions", {"account_ref": "a_l01", "limit": 5})

    refs = [t["transaction_ref"] for t in body["data"]["transactions"]]
    assert refs == ["t_l07", "t_l01", "t_l02", "t_l03", "t_l04"]


def test_list_transactions_default_limit_is_five_and_max_is_enforced(
    client: TestClient, headers: dict[str, str]
) -> None:
    default = _post(client, headers, "list_transactions", {"account_ref": "a_l01"})
    assert len(default["data"]["transactions"]) == 5

    too_many = client.post(
        "/v1/tools/list_transactions",
        json={"account_ref": "a_l01", "limit": 500},
        headers=headers,
    )
    assert too_many.status_code == 422


def test_list_transactions_not_owner(client: TestClient, headers: dict[str, str]) -> None:
    body = _post(client, headers, "list_transactions", {"account_ref": "a_m01"})

    assert body == {"ok": False, "error": {"code": "not_owner"}}


def test_find_transactions_by_amount_finds_only_own(
    client: TestClient, headers: dict[str, str]
) -> None:
    body = _post(client, headers, "find_transactions", {"amount_minor": 24900})

    assert [t["transaction_ref"] for t in body["data"]["transactions"]] == ["t_l01"]
    assert body["data"]["transactions"][0]["card_ref"] == "c_k7f3a"


def test_find_transactions_does_not_leak_other_persona_data(
    client: TestClient, headers: dict[str, str]
) -> None:
    # 4500 gr to apteka Marka; Lena nie może jej zobaczyć żadnym filtrem.
    assert _post(client, headers, "find_transactions", {"amount_minor": 4500})["data"] == {
        "transactions": []
    }
    marek = {**headers, "X-Persona-Id": "pers_marek"}
    found = _post(client, marek, "find_transactions", {"counterparty": "apteka"})
    assert [t["transaction_ref"] for t in found["data"]["transactions"]] == ["t_m01"]
    assert _post(client, headers, "find_transactions", {"account_ref": "a_m01"}) == {
        "ok": False,
        "error": {"code": "not_owner"},
    }


def test_find_transactions_counterparty_wildcards_are_literal(
    client: TestClient, headers: dict[str, str]
) -> None:
    body = _post(client, headers, "find_transactions", {"counterparty": "%"})

    assert body["data"]["transactions"] == []


def test_read_tools_are_audited(client: TestClient, headers: dict[str, str]) -> None:
    _post(client, headers, "get_balance", {"account_ref": "a_m01"})

    entries = client.get("/v1/audit", headers=headers).json()["data"]["entries"]
    last = entries[-1]
    assert (last["tool"], last["phase"], last["outcome"]) == ("get_balance", "read", "not_owner")


def test_search_text_is_not_retained_in_audit(client: TestClient, headers: dict[str, str]) -> None:
    for body in (
        {"counterparty": "synthetic.person@example.invalid"},
        {"counterparty": "4111111111111111", "account_ref": "a_m01"},
        {"counterparty": "synthetic.person@example.invalid", "account_ref": "missing"},
    ):
        result = _post(client, headers, "find_transactions", dict(body))
        assert result == (
            {"ok": True, "data": {"transactions": []}}
            if "account_ref" not in body
            else {
                "ok": False,
                "error": {"code": "not_owner" if body["account_ref"] == "a_m01" else "not_found"},
            }
        )
        audit = client.get("/v1/audit", headers=headers)
        assert audit.status_code == 200
        assert body["counterparty"] not in audit.text
        entry = audit.json()["data"]["entries"][-1]
        assert entry["params"]["counterparty_supplied"] is True
        assert "counterparty" not in entry["params"]
        assert entry["tool"] == "find_transactions"
        assert entry["params"]["counterparty_supplied"] is True
