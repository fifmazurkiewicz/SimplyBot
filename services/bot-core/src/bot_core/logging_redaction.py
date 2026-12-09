"""Redakcja PII w logach aplikacji (CORE-10, D-83).

Używa tej samej redakcji co zapytania do Raggera (`persona.masking.redact_pii`).
Gdy redakcja się nie powiedzie, rekord traci treść zamiast ją wyciec.

Ważne:
- Nie ustawiamy `record.args = None` — uvicorn AccessFormatter rozpakowuje `args`.
- Redakcja musi iść **po** `Logger.makeRecord` (po `extra`), bo uvicorn wkłada
  `color_message` z `%d`/`%s` dopiero w `extra`. Fabryka `LogRecord` jest za wcześnie:
  wtedy `ColourizedFormatter` podmienia `msg` na niesformatowane `color_message`.
"""

from __future__ import annotations

import contextlib
import logging
import traceback
from typing import Any

from bot_core.persona.masking import redact_pii

_FAILED = "[log nieredagowalny]"
_installed = False
_original_make_record = logging.Logger.makeRecord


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


def _format_color_message(record: logging.LogRecord) -> None:
    """Dopasuj `color_message` do tych samych args co `msg` (uvicorn start / bind)."""
    color = record.__dict__.get("color_message")
    if not isinstance(color, str):
        return
    args = record.args
    if args:
        with contextlib.suppress(TypeError, ValueError):
            color = color % args
    record.__dict__["color_message"] = redact_pii(color)


def _redact_record(record: logging.LogRecord) -> None:
    try:
        if record.name == "uvicorn.access" and record.args is not None:
            # AccessFormatter buduje linię z krotki args — nie wolno jej zerować.
            record.args = _redact_args(record.args)
            if isinstance(record.msg, str):
                record.msg = redact_pii(record.msg)
            _format_color_message(record)
        else:
            # Najpierw color_message (potrzebuje args), potem msg; pusta krotka zamiast None.
            _format_color_message(record)
            record.msg = redact_pii(record.getMessage())
            record.args = ()
        if record.exc_info and record.exc_info[0] is not None and not record.exc_text:
            record.exc_text = redact_pii("".join(traceback.format_exception(*record.exc_info)))
        if record.stack_info:
            record.stack_info = redact_pii(record.stack_info)
    except Exception:
        record.msg, record.args, record.exc_text = _FAILED, (), None


def install_log_redaction() -> None:
    """Idempotentnie owija `Logger.makeRecord` (po `extra`, w tym uvicorn color_message)."""
    global _installed  # noqa: PLW0603
    if _installed:
        return

    def make_record(
        self: logging.Logger,
        name: str,
        level: int,
        fn: str,
        lno: int,
        msg: object,
        args: Any,
        exc_info: Any,
        func: str | None = None,
        extra: dict[str, Any] | None = None,
        sinfo: str | None = None,
    ) -> logging.LogRecord:
        record = _original_make_record(
            self, name, level, fn, lno, msg, args, exc_info, func, extra, sinfo
        )
        _redact_record(record)
        return record

    logging.Logger.makeRecord = make_record  # type: ignore[assignment,method-assign]
    _installed = True
