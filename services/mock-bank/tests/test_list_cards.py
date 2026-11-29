"""Narzędzie list_cards: odczyt kart wybranej persony (A-01, ADR 0001 §4)."""

from fastapi.testclient import TestClient


def test_list_cards_returns_masked_cards_for_persona(
    client: TestClient,
    headers: dict[str, str],
) -> None:
    response = client.post("/v1/tools/list_cards", json={}, headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert body == {
        "ok": True,
        "data": {
            "cards": [
                {
                    "card_ref": "c_k7f3a",
                    "card_type": "debit",
                    "last4": "4321",
                    "status": "active",
                },
                {
                    "card_ref": "c_k19bd",
                    "card_type": "credit",
                    "last4": "8765",
                    "status": "active",
                },
            ]
        },
    }


def test_list_cards_other_persona_has_different_cards(
    client: TestClient,
    headers: dict[str, str],
) -> None:
    headers = {**headers, "X-Persona-Id": "pers_marek"}
    response = client.post("/v1/tools/list_cards", json={}, headers=headers)

    assert response.status_code == 200
    cards = response.json()["data"]["cards"]
    assert len(cards) == 1
    assert cards[0]["last4"] == "0012"


def test_list_cards_requires_service_auth(client: TestClient, headers: dict[str, str]) -> None:
    bad = {**headers, "Authorization": "Bearer wrong"}
    response = client.post("/v1/tools/list_cards", json={}, headers=bad)

    assert response.status_code == 401


def test_list_cards_unknown_persona_returns_not_found(
    client: TestClient,
    headers: dict[str, str],
) -> None:
    headers = {**headers, "X-Persona-Id": "pers_unknown"}
    response = client.post("/v1/tools/list_cards", json={}, headers=headers)

    assert response.status_code == 200
    assert response.json() == {"ok": False, "error": {"code": "not_found"}}


def test_list_cards_writes_audit_read_entry(client: TestClient, headers: dict[str, str]) -> None:
    client.post("/v1/tools/list_cards", json={}, headers=headers)

    audit = client.get("/v1/audit", headers=headers)
    assert audit.status_code == 200
    entries = audit.json()["data"]["entries"]
    assert any(e["tool"] == "list_cards" and e["phase"] == "read" for e in entries)
