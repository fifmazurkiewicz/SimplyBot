"""Maskowanie wyników narzędzi przed promptem (D-05, D-71, R-06; REV-02…04, REV-08)."""

from __future__ import annotations

import re

import pytest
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


def test_spaced_iban_and_bare_nrb_in_retained_strings_are_fully_masked() -> None:
    """REV-03: NRB 26 cyfr i IBAN ze spacjami — nie może zostać końcówka."""
    prompt = tool_result_for_prompt(
        {
            "effect": {
                "action": "block_card",
                "mode": "PL61 1090 1014 0000 0712 1981 2874 / 61109010140000071219812874",
            },
            "last4": "4321",
        }
    )

    assert "0712 1981 2874" not in prompt
    assert "61109010140000071219812874" not in prompt
    assert "PL61" not in prompt
    assert "*4321" in prompt
    assert "****" in prompt


def test_int_pan_and_int_last4_are_scrubbed() -> None:
    prompt = tool_result_for_prompt({"card_number": 4111111111114321, "last4": 4321})
    assert "4111111111114321" not in prompt
    assert "*4321" in prompt


@pytest.mark.parametrize(
    "secret_key",
    [
        "pin",
        "PIN",
        "pin ",
        "cvv",
        "cvv2",
        "cvc",
        "card_pin",
        "new_password",
        "password",
        "haslo",
        "security_code",
        "otp",
    ],
)
def test_secret_keys_never_reach_prompt_after_key_normalization(secret_key: str) -> None:
    raw = {"last4": "4321", secret_key: "9911"}

    prompt = tool_result_for_prompt(raw)

    assert "9911" not in prompt
    assert "*4321" in prompt


def test_allowlist_drops_unknown_fields_including_free_text_secrets() -> None:
    """REV-04: nieznane pola (np. note z PIN) poza kontraktem — odrzucane."""
    raw = {
        "cards": [
            {
                "card_ref": "c_k7f3a",
                "card_type": "debit",
                "last4": "4321",
                "status": "active",
                "full_pan": "4111111111114321",
                "owner_ssn": "12345678901",
            }
        ],
        "note": "PIN: 9911, kod CVV 123",
    }

    prompt = tool_result_for_prompt(raw)

    assert "4111111111114321" not in prompt
    assert "12345678901" not in prompt
    assert "9911" not in prompt
    assert "full_pan" not in prompt
    assert "owner_ssn" not in prompt
    assert "note" not in prompt
    assert "*4321" in prompt


def test_free_text_secret_phrases_scrubbed_when_value_retained() -> None:
    prompt = tool_result_for_prompt({"mode": "PIN: 9911, kod CVV 123", "last4": "4321"})
    assert "9911" not in prompt
    assert re.search(r"\b123\b", prompt) is None
    assert "[ukryte]" in prompt


@pytest.mark.parametrize(
    "phrase",
    [
        "PIN to 9911",
        "pin=9911",
        "PIN: 9911",
        "hasło 1234",
        "kod cvv jest 123",
        "kod CVV to 456",
    ],
)
def test_free_text_secret_variants_with_fillers_are_scrubbed(phrase: str) -> None:
    """IND-REV-04 follow-up: warianty z wypełniaczami (PIN to… / kod cvv jest…)."""
    digits = re.findall(r"\d{3,8}", phrase)
    prompt = tool_result_for_prompt({"mode": phrase, "last4": "4321"})
    for value in digits:
        assert value not in prompt
    assert "[ukryte]" in prompt
    assert "*4321" in prompt


def test_property_style_random_secret_key_containing_pin_or_cvv() -> None:
    for key in ("my_pin_code", "userCvvValue", "x_security_code_y"):
        value = "884422"
        prompt = tool_result_for_prompt({key: value, "last4": "4321"})
        assert value not in prompt
        assert "*4321" in prompt


def test_account_number_iban_card_number_keys_are_removed() -> None:
    prompt = tool_result_for_prompt(
        {
            "account_number": "12345678901234567890123456",
            "iban": "PL61109010140000071219812874",
            "card_number": "4111111111114321",
            "number": "4111111111119999",
            "last4": "4321",
        }
    )
    assert "12345678901234567890123456" not in prompt
    assert "4111111111114321" not in prompt
    assert "4111111111119999" not in prompt
    assert re.search(r"PL61", prompt) is None
    assert "*4321" in prompt
