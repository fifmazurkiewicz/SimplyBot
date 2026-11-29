"""audit_log: każdy odczyt, prepare, commit i odmowa (ADR 0001 §4, D-80)."""

from fastapi.testclient import TestClient


def test_audit_records_prepare_commit_and_refusal(
    client: TestClient,
    headers: dict[str, str],
) -> None:
    client.post("/v1/tools/list_cards", json={}, headers=headers)
    client.post(
        "/v1/tools/block_card/prepare",
        json={"card_ref": "c_m0012", "mode": "permanent"},
        headers=headers,
    )
    prep_ok = client.post(
        "/v1/tools/block_card/prepare",
        json={"card_ref": "c_k7f3a", "mode": "permanent"},
        headers=headers,
    ).json()["data"]
    client.post(
        "/v1/tools/block_card/commit",
        json={"confirmation_id": prep_ok["confirmation_id"]},
        headers=headers,
    )

    audit = client.get("/v1/audit", headers=headers).json()["data"]["entries"]
    phases = {(e["tool"], e["phase"]) for e in audit}

    assert ("list_cards", "read") in phases
    assert ("block_card", "prepare") in phases
    assert ("block_card", "commit") in phases
    refused = [
        e
        for e in audit
        if e["tool"] == "block_card" and e["phase"] == "prepare" and e["outcome"] == "not_owner"
    ]
    assert refused


def test_audit_masks_sensitive_params(client: TestClient, headers: dict[str, str]) -> None:
    client.post(
        "/v1/tools/block_card/prepare",
        json={"card_ref": "c_k7f3a", "mode": "permanent"},
        headers=headers,
    )

    audit = client.get("/v1/audit", headers=headers).json()["data"]["entries"]
    prep_entry = next(e for e in audit if e["tool"] == "block_card" and e["phase"] == "prepare")
    params = prep_entry["params"]
    assert "card_ref" in params
    assert params.get("last4") is None
