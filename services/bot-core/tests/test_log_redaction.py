"""CORE-10: redakcja PII w logach aplikacji (R-09, D-83) — jedna implementacja z masking."""

from __future__ import annotations

import logging

import pytest
from bot_core.logging_redaction import install_log_redaction
from bot_core.persona.masking import redact_for_search, redact_pii

PII = {
    "pan": ("karta 4111 1111 1111 1111 zablokowana", "4111 1111 1111 1111"),
    "nrb": ("konto 12345678901234567890123456", "12345678901234567890123456"),
    "iban": ("iban PL61 1090 1014 0000 0712 1981 2874", "1090 1014"),
    "pesel": ("pesel 44051401359", "44051401359"),
    "phone": ("dzwoń +48 600 100 200", "600 100 200"),
    "email": ("pisz na jan.kowalski@example.com", "jan.kowalski"),
    "pin": ("pin do karty to 9911", "9911"),
    "cvv": ("cvv 123", "123"),
}


@pytest.mark.parametrize("name", PII)
def test_logs_never_contain_pii(name: str, caplog: pytest.LogCaptureFixture) -> None:
    install_log_redaction()
    message, secret = PII[name]
    with caplog.at_level(logging.INFO):
        logging.getLogger("bot_core.test").info(message)
        logging.getLogger("bot_core.test").info("wypowiedź: %s", message)
    assert secret not in caplog.text
    assert "wypowiedź" in caplog.text  # reszta komunikatu zostaje do diagnozy


def test_pii_in_traceback_is_redacted(caplog: pytest.LogCaptureFixture) -> None:
    install_log_redaction()
    with caplog.at_level(logging.ERROR):
        try:
            raise ValueError("zły numer 4111 1111 1111 1111 i pin 9911")
        except ValueError:
            logging.getLogger("bot_core.test").exception("turn failed")
    assert "4111 1111 1111 1111" not in caplog.text
    assert "9911" not in caplog.text
    assert "ValueError" in caplog.text


def test_install_is_idempotent_and_shares_one_redaction_with_search() -> None:
    install_log_redaction()
    install_log_redaction()
    text = "mail a@b.pl pesel 44051401359 tel 600 100 200 pan 4111111111111111"
    assert redact_for_search(text) == redact_pii(text)
    assert "44051401359" not in redact_pii(text)
