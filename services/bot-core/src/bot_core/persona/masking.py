"""Maskowanie wyników narzędzi przed promptem LLM (D-05, D-71, ADR 0001 §4)."""

from __future__ import annotations

import json
import re
from typing import Any

# Klucze, których wartości nigdy nie wolno wpuścić do promptu (D-05).
_SECRET_KEYS = frozenset(
    {
        "pin",
        "cvv",
        "cvc",
        "password",
        "passwd",
        "haslo",
        "hasło",
        "secret",
        "otp",
        "pan",
    }
)

# Pełny numer karty (13–19 cyfr, opcjonalne spacje/myślniki).
_PAN = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")
# IBAN: 2 litery + 2 cyfry + do 30 alfanumerycznych.
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{10,30}\b", re.IGNORECASE)


def tool_result_for_prompt(data: Any) -> str:
    """Buduje tekst do promptu: bez sekretów, z zamaskowanymi PAN/IBAN i last4."""
    cleaned = _scrub(data)
    return json.dumps(cleaned, ensure_ascii=False, separators=(",", ":"))


def _scrub(value: Any) -> Any:
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for key, item in value.items():
            if key.lower() in _SECRET_KEYS:
                continue
            if key == "last4" and isinstance(item, str) and re.fullmatch(r"\d{4}", item):
                out[key] = f"*{item}"
            else:
                out[key] = _scrub(item)
        return out
    if isinstance(value, list):
        return [_scrub(item) for item in value]
    if isinstance(value, str):
        return _mask_string(value)
    return value


def _mask_string(text: str) -> str:
    def pan_repl(match: re.Match[str]) -> str:
        digits = re.sub(r"\D", "", match.group(0))
        return f"*{digits[-4:]}" if len(digits) >= 4 else "****"

    text = _PAN.sub(pan_repl, text)
    text = _IBAN.sub("****", text)
    return text
