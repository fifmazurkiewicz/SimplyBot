"""Maskowanie wyników narzędzi przed promptem (D-05, D-71, R-06 podstawy)."""

from bot_core.persona.masking import tool_result_for_prompt


def test_card_last4_is_shown_masked_not_as_full_pan() -> None:
    raw = {
        "cards": [
            {"card_ref": "c_k7f3a", "card_type": "debit", "last4": "4321", "status": "active"},
            {"card_ref": "c_k19bd", "card_type": "credit", "last4": "8765", "status": "active"},
        ]
    }

    prompt = tool_result_for_prompt(raw)

    assert "*4321" in prompt
    assert "*8765" in prompt
    assert "c_k7f3a" in prompt


def test_full_pan_and_iban_are_redacted_from_prompt() -> None:
    raw = {
        "pan": "4111111111114321",
        "iban": "PL61109010140000071219812874",
        "note": "karta 4111 1111 1111 4321",
    }

    prompt = tool_result_for_prompt(raw)

    assert "4111111111114321" not in prompt
    assert "4111 1111 1111 4321" not in prompt
    assert "PL61109010140000071219812874" not in prompt
    assert "*4321" in prompt or "****" in prompt


def test_pin_password_cvv_never_reach_prompt() -> None:
    raw = {
        "card": {
            "last4": "4321",
            "pin": "9911",
            "PIN": "9911",
            "cvv": "123",
            "cvc": "456",
            "password": "hunter2",
            "haslo": "sekret",
        }
    }

    prompt = tool_result_for_prompt(raw)
    lowered = prompt.lower()

    assert "9911" not in prompt
    assert "123" not in prompt
    assert "456" not in prompt
    assert "hunter2" not in prompt
    assert "sekret" not in prompt
    assert "pin" not in lowered
    assert "cvv" not in lowered
    assert "cvc" not in lowered
    assert "password" not in lowered
    assert "haslo" not in lowered
    assert "*4321" in prompt
