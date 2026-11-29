"""Redakcja PII i sekretów przed wysłaniem treści poza proces (Langfuse, D-83).

To siatka regexowa, nie gwarancja: imion, nazwisk i adresów nie wykrywa (dane w MVP są
fikcyjne, OPS-02). Przed danymi prawdziwymi trzeba ją zastąpić redakcją modelową.
"""

import re
from typing import Any

# Kolejność ma znaczenie: od najbardziej szczegółowych wzorców do ogólnych ciągów cyfr.
_DIGIT_WORDS = (
    r"zero|jeden|jedna|dwa|dwie|trzy|cztery|pięć|piec|sześć|szesc|siedem|osiem|"
    r"dziewięć|dziewiec"
)
_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(?i)\b(?:sk|pk)-[a-z0-9_-]{8,}"), "[SEKRET]"),
    (re.compile(r"(?i)\bbearer\s+[a-z0-9._~+/=-]{8,}"), "Bearer [SEKRET]"),
    (re.compile(r"(?i)\b[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}\b"), "[EMAIL]"),
    # Wartość po słowie kluczowym ("PIN to 1234", "hasło: abc", "token=xyz").
    (
        re.compile(
            r"(?i)\b(pin|cvv|cvc|hasło|haslo|password|token|secret|api[_ -]?key)\b"
            r"(\W{0,12}(?:to|jest|is)?\W{0,12})[^\s,;]{3,}"
        ),
        r"\1\2[SEKRET]",
    ),
    # NRB / IBAN PL: 26 cyfr z opcjonalnym prefiksem PL i separatorami.
    (re.compile(r"(?i)\b(?:PL)?[ -]?\d{2}(?:[ -]?\d{4}){6}\b"), "[NRB]"),
    # PAN: 13-19 cyfr z opcjonalnymi spacjami/myślnikami.
    (re.compile(r"\b(?:\d[ -]?){12,18}\d\b"), "[PAN]"),
    (re.compile(r"\b\d{11}\b"), "[PESEL]"),
    # Telefony i inne długie ciągi (7+ cyfr po usunięciu separatorów).
    (re.compile(r"(?<!\w)\+?(?:\d[ -]?){6,}\d\b"), "[NUMER]"),
    # ASR zapisuje cyfry słowami: 6+ słów-cyfr z rzędu.
    (re.compile(rf"(?i)\b(?:(?:{_DIGIT_WORDS})\b[\s,.-]*){{6,}}"), "[CIĄG_CYFR] "),
    # Długie nieprzezroczyste ciągi wyglądające na klucz lub token.
    (re.compile(r"\b[A-Za-z0-9_-]{32,}\b"), "[SEKRET]"),
]


def redact(text: str) -> str:
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def redact_value(value: Any) -> Any:
    """Rekurencyjnie redaguje napisy w strukturach JSON-podobnych."""
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, dict):
        return {str(key): redact_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact_value(item) for item in value]
    return value
