"""Maskowanie wyników narzędzi przed promptem LLM (D-05, D-71, ADR 0001 §4)."""

from __future__ import annotations

import json
import re
from typing import Any

# Allowlista pól wyniku narzędzi w prompcie (list_cards / block_card).
_SAFE_KEYS = frozenset(
    {
        "cards",
        "card",
        "card_ref",
        "card_type",
        "last4",
        "status",
        "confirmation_id",
        "effect",
        "action",
        "mode",
        "result",
        "tool",
    }
)

# Sekret / pełny identyfikator płatniczy — dopasowanie po znormalizowanym kluczu (REV-02/03).
_SECRET_KEY_RE = re.compile(
    r"pin|cvv|cvc|pass|has[łl]o|secret|otp|token|security_?code|"
    r"account_number|^iban$|card_number|^number$|^pan$",
    re.IGNORECASE,
)

# Pełny numer karty (13–19 cyfr, opcjonalne spacje/myślniki).
_PAN = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")
# Polski NRB: dokładnie 26 cyfr.
_NRB = re.compile(r"(?<!\d)\d{26}(?!\d)")
# IBAN ze spacjami lub bez (REV-03).
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]){11,30}\b", re.IGNORECASE)
# PIN/CVV w tekście swobodnym (gdy wartość jednak zostanie w allowliście).
# Łapie też warianty z wypełniaczami: „PIN to 9911”, „kod cvv jest 123”.
_FREE_SECRET = re.compile(
    r"(?i)\b(?:pin|cvv2?|cvc|has[łl]o|password|kod\s+cvv)\b"
    r"(?:\W+\w+){0,3}\W{0,3}\d{3,8}"
)
# Redakcja zapytania do Raggera (ADR 0001 §3, CORE-05 REV-06).
_EMAIL = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
_PHONE = re.compile(r"(?<!\d)(?:\+?\d[\d\s-]{7,}\d)(?!\d)")
_PESEL = re.compile(r"(?<!\d)\d{11}(?!\d)")


def redact_for_search(query: str) -> str:
    """Redaguje PII w `search_query` przed KnowledgeClient (D-79)."""
    text = _mask_string(query)
    text = _EMAIL.sub("[email]", text)
    # PESEL przed telefonem — 11 cyfr nie może spaść w `[telefon]`.
    text = _PESEL.sub("[pesel]", text)
    text = _PHONE.sub("[telefon]", text)
    return text


def tool_result_for_prompt(data: Any) -> str:
    """Buduje tekst do promptu: allowlista pól, bez sekretów, z zamaskowanymi PAN/IBAN/NRB."""
    cleaned = _scrub(data)
    return json.dumps(cleaned, ensure_ascii=False, separators=(",", ":"))


def _normalize_key(key: str) -> str:
    return key.strip().lower().replace("-", "_")


def _is_secret_key(key: str) -> bool:
    return _SECRET_KEY_RE.search(_normalize_key(key)) is not None


def _scrub(value: Any) -> Any:
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                continue
            norm = _normalize_key(key)
            if _is_secret_key(norm):
                continue
            if norm not in _SAFE_KEYS:
                continue
            if norm == "last4":
                masked = _mask_last4(item)
                if masked is not None:
                    out[key] = masked
                    continue
            out[key] = _scrub(item)
        return out
    if isinstance(value, list):
        return [_scrub(item) for item in value]
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        text = str(value)
        if len(text) >= 12:
            return _mask_string(text)
        return value
    if isinstance(value, str):
        return _mask_string(value)
    return value


def _mask_last4(item: Any) -> str | None:
    if isinstance(item, int) and 0 <= item <= 9999:
        return f"*{item:04d}"
    if isinstance(item, str) and re.fullmatch(r"\d{4}", item):
        return f"*{item}"
    return None


def _mask_string(text: str) -> str:
    def pan_or_nrb_repl(match: re.Match[str]) -> str:
        digits = re.sub(r"\D", "", match.group(0))
        return f"*{digits[-4:]}" if len(digits) >= 4 else "****"

    text = _FREE_SECRET.sub("[ukryte]", text)
    text = _IBAN.sub("****", text)
    text = _NRB.sub(pan_or_nrb_repl, text)
    text = _PAN.sub(pan_or_nrb_repl, text)
    return text
