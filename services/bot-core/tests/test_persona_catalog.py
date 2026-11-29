"""Katalog person i kontrakt wyboru „dzwonię jako” (D-66, D-71, CORE-07)."""

from typing import Any

from bot_core.config import Settings
from bot_core.main import create_app
from fastapi.testclient import TestClient


def settings(**overrides: Any) -> Settings:
    return Settings(_env_file=None, environment="test", **overrides)


def test_list_personas_includes_default_matching_mock_bank_seed() -> None:
    client = TestClient(create_app(settings()))

    response = client.get("/v1/personas")

    assert response.status_code == 200
    body = response.json()
    ids = {p["id"] for p in body["personas"]}
    assert ids == {"pers_lena", "pers_marek", "pers_anna", "pers_tomasz"}
    assert body["default_persona_id"] == "pers_lena"
    default = next(p for p in body["personas"] if p["id"] == "pers_lena")
    assert default["default"] is True
    assert default["name"] == "Lena"
    assert "email" not in default
    assert "phone" not in default


def test_new_conversation_assigns_default_persona_when_omitted() -> None:
    app = create_app(settings())
    client = TestClient(app)

    response = client.post("/v1/conversations", json={"channel": "text"})

    assert response.status_code == 201
    body = response.json()
    assert body["persona_id"] == "pers_lena"
    stored = app.state.store.get(body["conversation_id"])
    assert stored is not None
    assert stored.persona_id == "pers_lena"


def test_new_conversation_keeps_explicit_persona() -> None:
    app = create_app(settings())
    client = TestClient(app)

    response = client.post(
        "/v1/conversations", json={"channel": "text", "persona_id": "pers_marek"}
    )

    assert response.status_code == 201
    body = response.json()
    assert body["persona_id"] == "pers_marek"
    stored = app.state.store.get(body["conversation_id"])
    assert stored is not None
    assert stored.persona_id == "pers_marek"


def test_unknown_persona_is_rejected() -> None:
    client = TestClient(create_app(settings()))

    response = client.post(
        "/v1/conversations", json={"channel": "text", "persona_id": "pers_unknown"}
    )

    assert response.status_code == 422


def test_turn_extra_persona_id_does_not_change_conversation_persona() -> None:
    """REV-05: tura z dodatkowym persona_id nie podmienia Conversation.persona_id."""
    app = create_app(settings())
    client = TestClient(app)

    created = client.post("/v1/conversations", json={"channel": "text", "persona_id": "pers_lena"})
    assert created.status_code == 201
    conversation_id = created.json()["conversation_id"]

    turn = client.post(
        f"/v1/conversations/{conversation_id}/turns",
        json={"text": "cześć", "persona_id": "pers_marek"},
    )
    assert turn.status_code == 200

    stored = app.state.store.get(conversation_id)
    assert stored is not None
    assert stored.persona_id == "pers_lena"


def test_profile_id_from_client_is_ignored_until_core_14() -> None:
    """REV-05: profile_id od klienta nie trafia do store (do CORE-14)."""
    app = create_app(settings())
    client = TestClient(app)

    response = client.post(
        "/v1/conversations",
        json={"channel": "text", "persona_id": "pers_lena", "profile_id": "attacker-profile"},
    )
    assert response.status_code == 201
    stored = app.state.store.get(response.json()["conversation_id"])
    assert stored is not None
    assert stored.profile_id is None
