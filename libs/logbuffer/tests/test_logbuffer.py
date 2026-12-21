"""Sekrety nie trafiają do bufora, a bufor jest pierścieniem z filtrami."""

import logging

import logbuffer
import pytest


def _record(msg: str, **extra: object) -> logging.LogRecord:
    record = logging.makeLogRecord({"msg": msg, "name": "test", "levelname": "INFO"})
    record.__dict__.update(extra)
    return record


@pytest.mark.parametrize(
    "leak",
    [
        "Authorization: Bearer abcdefgh12345678",
        "GET /x?key=AIzaSyA1234567890abcdefghijklmn",
        "openrouter sk-or-v1-0123456789abcdef",
        "cookie sb_session=deadbeefdeadbeef; path=/",
        "api_key='supersecretvalue'",
    ],
)
def test_secrets_are_masked_in_messages_details_and_exceptions(leak: str) -> None:
    record = _record(leak, upstream={"note": leak})
    record.exc_text = f"Traceback: {leak}"
    text = str(logbuffer.to_entry(record))
    for secret in (
        "abcdefgh12345678",
        "AIzaSyA1234567890",
        "0123456789abcdef",
        "deadbeefdeadbeef",
        "supersecretvalue",
    ):
        assert secret not in text


def test_registered_secret_is_masked_even_without_a_known_shape() -> None:
    logbuffer.register_secrets(["plain-configured-value"])
    entry = logbuffer.to_entry(_record("call with plain-configured-value", token="x" * 20))
    assert "plain-configured-value" not in str(entry)
    assert entry["details"]["token"] != "x" * 20


def test_buffer_drops_oldest_and_filters_by_level_text_and_ids() -> None:
    buffer = logbuffer.LogBuffer(capacity=3)
    for index, level in enumerate(["INFO", "INFO", "WARNING", "ERROR"]):
        buffer.append(
            {"level": level, "msg": f"m{index}", "conversation_id": "a" if index < 3 else "b"}
        )
    assert [e["msg"] for e in buffer.query()] == ["m1", "m2", "m3"]
    assert [e["msg"] for e in buffer.query(level="WARNING")] == ["m2", "m3"]
    assert [e["msg"] for e in buffer.query(conversation_id="a")] == ["m1", "m2"]
    assert [e["msg"] for e in buffer.query(q="M3")] == ["m3"]
