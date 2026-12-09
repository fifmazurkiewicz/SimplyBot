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


def test_percent_format_args_are_not_nulled_after_redaction(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """H2: args=None dawało literalne %s/%d i psuło uvicorn AccessFormatter."""
    install_log_redaction()
    with caplog.at_level(logging.INFO):
        logging.getLogger("bot_core.test").info("%s://%s:%d", "http", "127.0.0.1", 8080)
    assert "[%d]" not in caplog.text
    assert "%s://%s:%d" not in caplog.text
    assert "http://127.0.0.1:8080" in caplog.text
    assert all(getattr(rec, "args", ()) is not None for rec in caplog.records)


def test_uvicorn_access_args_tuple_stays_unpackable() -> None:
    from bot_core.logging_redaction import _redact_record

    record = logging.LogRecord(
        name="uvicorn.access",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg='%s - "%s %s HTTP/%s" %d',
        args=("127.0.0.1:1", "GET", "/v1/health", "1.1", 200),
        exc_info=None,
    )
    _redact_record(record)
    args = record.args
    assert isinstance(args, tuple) and len(args) == 5
    client_addr, method, full_path, http_version, status_code = args
    assert client_addr == "127.0.0.1:1"
    assert method == "GET"
    assert full_path == "/v1/health"
    assert http_version == "1.1"
    assert status_code == 200


def test_uvicorn_startup_logs_format_with_color_message() -> None:
    """Po #213: ColourizedFormatter podmienia msg→color_message z %d/%s po wyzerowaniu args."""
    import io

    from uvicorn.logging import DefaultFormatter

    install_log_redaction()
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(DefaultFormatter("%(levelprefix)s %(message)s", use_colors=True))
    log = logging.getLogger("uvicorn.error")
    log.handlers.clear()
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    log.propagate = False

    # Jak uvicorn.server / config.bind_socket
    log.info(
        "Started server process [%d]",
        4242,
        extra={"color_message": "Started server process [%d]"},
    )
    log.info(
        "Uvicorn running on %s://%s:%d (Press CTRL+C to quit)",
        "http",
        "127.0.0.1",
        8080,
        extra={"color_message": "Uvicorn running on %s://%s:%d (Press CTRL+C to quit)"},
    )

    text = stream.getvalue()
    assert "Started server process [4242]" in text
    assert "Uvicorn running on http://127.0.0.1:8080" in text
    assert "Started server process [%d]" not in text
    assert "%s://%s:%d" not in text
