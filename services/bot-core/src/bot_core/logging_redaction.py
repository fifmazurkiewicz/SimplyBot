"""Redakcja PII w logach aplikacji (CORE-10, D-83): fabryka rekordów obejmuje wszystkie loggery.

Używa tej samej redakcji co zapytania do Raggera (`persona.masking.redact_pii`).
Gdy redakcja się nie powiedzie, rekord traci treść zamiast ją wyciec.
"""

from __future__ import annotations

import logging
import traceback
from typing import Any

from bot_core.persona.masking import redact_pii

_FAILED = "[log nieredagowalny]"
_installed = False


def _redact_record(record: logging.LogRecord) -> None:
    try:
        record.msg = redact_pii(record.getMessage())
        record.args = None
        if record.exc_info and record.exc_info[0] is not None and not record.exc_text:
            record.exc_text = redact_pii("".join(traceback.format_exception(*record.exc_info)))
        if record.stack_info:
            record.stack_info = redact_pii(record.stack_info)
    except Exception:
        record.msg, record.args, record.exc_text = _FAILED, None, None


def install_log_redaction() -> None:
    """Idempotentnie owija `LogRecordFactory`."""
    global _installed  # noqa: PLW0603
    if _installed:
        return
    previous = logging.getLogRecordFactory()

    def factory(*args: Any, **kwargs: Any) -> logging.LogRecord:
        record = previous(*args, **kwargs)
        _redact_record(record)
        return record

    logging.setLogRecordFactory(factory)
    _installed = True
