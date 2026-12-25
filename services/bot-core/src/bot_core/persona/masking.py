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
# Polski NRB: 26 cyfr, opcjonalne spacje między grupami (REV-04 independent).
_NRB = re.compile(r"(?<!\d)(?:\d[ ]?){25}\d(?!\d)")
# IBAN ze spacjami lub bez.
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]){11,30}\b", re.IGNORECASE)
# PIN/CVV/kod + 3–8 cyfr („PIN to 9911”, „kod 4821”, „kod PIN: 1234”).
_FREE_SECRET = re.compile(
    r"(?i)\b(?:pin|cvv2?|cvc|has[łl]o|password|kod(?:\s+pin)?|numer\s+pin)\b"
    r"(?:\W+\w+){0,3}\W{0,3}\d{3,8}"
)
# Jawne ujawnienie hasła bez cyfr („moje hasło to Abc!”) — tylko w zapytaniach do Raggera.
_SPOKEN_SECRET = re.compile(r"(?i)\b(?:has[łl]o|password)\s*(?:to|is|[:=])\s*\S+")
# Redakcja zapytania do Raggera (ADR 0001 §3, CORE-05 REV-06).
_EMAIL = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
_PHONE = re.compile(r"(?<!\d)(?:\+?\d[\d\s-]{7,}\d)(?!\d)")
# PESEL: 11 cyfr ciągłych albo w grupach 3/3/3/2 (REV-04).
_PESEL = re.compile(r"(?<!\d)\d{11}(?!\d)")
_PESEL_SPACED = re.compile(r"(?<!\d)\d{3}\s\d{3}\s\d{3}\s\d{2}(?!\d)")


def contains_secret(text: str) -> bool:
    """Czy tekst zawiera dyktowany PAN albo PIN/CVV/hasło (CORE-10)."""
    return bool(_FREE_SECRET.search(text) or _PAN.search(text) or _NRB.search(text))


# Sekret dyktowany słowami: po słowie kluczowym 3+ cyfry, albo 6+ cyfr z rzędu (numer karty).
_DIGIT_WORD = (
    r"(?:zero|jeden|jedna|dwa|dwie|trzy|cztery|pi[ęe][ćc]|sze[śs][ćc]|siedem|osiem|dziewi[ęe][ćc])"
)
_WORD_SECRET = re.compile(
    rf"(?i)\b(?:pin|cvv2?|cvc|kod)\b(?:\W+\w+){{0,3}}?(?:\W+{_DIGIT_WORD}\b){{3,}}"
    rf"|(?:\b{_DIGIT_WORD}\b\W*){{6,}}"
)


def mask_secrets(text: str) -> str:
    """Tylko sekrety (PIN, CVV, hasło, numery kart i rachunków); reszta zostaje (D-131)."""
    return _WORD_SECRET.sub("[ukryte]", _SPOKEN_SECRET.sub("[ukryte]", _mask_string(text)))


_URL = re.compile(r"https?://[^\s)\]>\"']+", re.IGNORECASE)
# Identyfikatory techniczne (UUID dokumentu/chunka, request_id, trace_id, skrót treści): ich cyfry
# nie są PESEL-em ani telefonem. Wymagana litera a-f, żeby nie przepuścić numeru rachunku.
_TECH_ID = re.compile(
    r"(?<![0-9a-z])(?=[0-9-]*[a-f])"
    r"(?:[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}|[0-9a-f]{32,})(?![0-9a-z])",
    re.IGNORECASE,
)
_TECH_ID_OR_URL = re.compile(f"{_URL.pattern}|{_TECH_ID.pattern}", re.IGNORECASE)


def redact_pii(text: str, *, keep_urls: bool = False, keep_contacts: bool = False) -> str:
    """Jedyna redakcja PII: zapytania do Raggera (D-79) i logi aplikacji (CORE-10, D-83).

    PAN/NRB → `*ostatnie4`, IBAN → `****`, PIN/CVV/hasło → `[ukryte]`, e-mail, PESEL, telefon.
    `keep_urls` zostawia adresy http(s) nietknięte (odpowiedź z linkiem do źródła).
    `keep_contacts` (D-152) zostawia telefon i e-mail: dane kontaktowe banku z dokumentów nie są
    tajne, a bez nich bot nie poda infolinii. PIN/PAN/NRB/IBAN/PESEL/sekrety maskuje nadal.
    Identyfikatory techniczne (`_TECH_ID`) zostają zawsze.
    """
    protected = _TECH_ID_OR_URL if keep_urls else _TECH_ID
    out: list[str] = []
    end = 0
    for match in protected.finditer(text):
        out += [_redact_plain(text[end : match.start()], keep_contacts), match.group()]
        end = match.end()
    out.append(_redact_plain(text[end:], keep_contacts))
    return "".join(out)


def _redact_plain(text: str, keep_contacts: bool = False) -> str:
    text = _SPOKEN_SECRET.sub("[ukryte]", _mask_string(text))
    if not keep_contacts:
        text = _EMAIL.sub("[email]", text)
    # PESEL (także ze spacjami) przed telefonem — nie może spaść w `[telefon]`.
    text = _PESEL_SPACED.sub("[pesel]", text)
    text = _PESEL.sub("[pesel]", text)
    if not keep_contacts:
        text = _PHONE.sub("[telefon]", text)
    return text


redact_for_search = redact_pii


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
