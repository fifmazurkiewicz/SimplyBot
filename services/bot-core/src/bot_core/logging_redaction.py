"""Redakcja PII w logach aplikacji (CORE-10, D-83): fabryka rekordów obejmuje wszystkie loggery.

Używa tej samej redakcji co zapytania do Raggera (`persona.masking.redact_pii`).
Gdy redakcja się nie powiedzie, rekord traci treść zamiast ją wyciec.

Ważne: nie ustawiamy `record.args = None` — uvicorn AccessFormatter rozpakowuje
`args` i wtedy pada z `TypeError: cannot unpack non-iterable NoneType object`.
Po sformatowaniu używamy pustej krotki `()`; dla `uvicorn.access` zostawiamy
strukturę args (redagując stringi w środku).
"""

from __future__ import annotations

import logging
import traceback
from typing import Any

from bot_core.persona.masking import redact_pii

_FAILED = "[log nieredagowalny]"
_installed = False


def _redact_value(value: Any) -> Any:
    if isinstance(value, str):
        return redact_pii(value)
    return value


def _redact_args(args: Any) -> Any:
    if isinstance(args, dict):
        return {key: _redact_value(item) for key, item in args.items()}
    if isinstance(args, tuple):
        return tuple(_redact_value(item) for item in args)
    if isinstance(args, list):
        return [_redact_value(item) for item in args]
    return _redact_value(args)


def _redact_record(record: logging.LogRecord) -> None:
    try:
        if record.name == "uvicorn.access" and record.args is not None:
            # AccessFormatter buduje linię z krotki args — nie wolno jej zerować.
            record.args = _redact_args(record.args)
            if isinstance(record.msg, str):
                record.msg = redact_pii(record.msg)
        else:
            # Redakcja na sformatowanej wiadomości; pusta krotka zamiast None.
            record.msg = redact_pii(record.getMessage())
            record.args = ()
        if record.exc_info and record.exc_info[0] is not None and not record.exc_text:
            record.exc_text = redact_pii("".join(traceback.format_exception(*record.exc_info)))
        if record.stack_info:
            record.stack_info = redact_pii(record.stack_info)
    except Exception:
        record.msg, record.args, record.exc_text = _FAILED, (), None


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
