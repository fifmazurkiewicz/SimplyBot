"""D-151: liczby, procenty i kwoty zapisane cyframi → polskie słowa tuż przed TTS.

Model zostawia cyfry („0,30%”, „12,50 zł”), więc strażnik `ungrounded_number` porównuje
je z dokumentem bez zgadywania zapisu słownego; słowa powstają dopiero tu, po walidacji.
"""

from __future__ import annotations

import re

_ONES = [
    *[
        "zero",
        "jeden",
        "dwa",
        "trzy",
        "cztery",
        "pięć",
        "sześć",
        "siedem",
        "osiem",
        "dziewięć",
        "dziesięć",
    ],  # noqa: E501
    *["jedenaście", "dwanaście", "trzynaście", "czternaście", "piętnaście", "szesnaście"],
    *["siedemnaście", "osiemnaście", "dziewiętnaście"],
]
_TENS = [
    *["_", "_", "dwadzieścia", "trzydzieści", "czterdzieści", "pięćdziesiąt"],
    *["sześćdziesiąt", "siedemdziesiąt", "osiemdziesiąt", "dziewięćdziesiąt"],
]
_HUNDREDS = [
    *["_", "sto", "dwieście", "trzysta", "czterysta", "pięćset"],
    *["sześćset", "siedemset", "osiemset", "dziewięćset"],
]
_SPACES = " \u00a0\u202f"
# Liczba całkowita (także z odstępem tysięcy) i ułamek po przecinku; nie rusza dat, godzin,
# kodów (SMS24, A4) ani liczb sklejonych z kropką/dwukropkiem.
_NUMBER = re.compile(
    rf"(?<![\w.,:/@#+-])(\d{{1,3}}(?:[{_SPACES}]\d{{3}})+|\d+)(?:,(\d+))?"
    r"(?![\w@]|[.,:/-]\d)(\s*(?:%|zł(?!\w)|PLN(?!\w)))?"
)
_MAX = 999_999_999


def _below_thousand(n: int) -> list[str]:
    words: list[str] = []
    if n >= 100:
        words.append(_HUNDREDS[n // 100])
        n %= 100
    if n >= 20:
        words.append(_TENS[n // 10])
        n %= 10
        if n:
            words.append(_ONES[n])
    elif n or not words:
        words.append(_ONES[n])
    return words


def _form(n: int, one: str, few: str, many: str) -> str:
    if n == 1:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


def integer_words(n: int) -> str:
    """Liczba całkowita 0..999 999 999 słowami (mianownik, rodzaj męski)."""
    if n == 0:
        return "zero"
    words: list[str] = []
    for size, one, few, many in (
        (10**6, "milion", "miliony", "milionów"),
        (1000, "tysiąc", "tysiące", "tysięcy"),
    ):
        part, n = divmod(n, size)
        if part:
            if part > 1:
                words += _below_thousand(part)
            words.append(_form(part, one, few, many))
    if n:
        words += _below_thousand(n)
    return " ".join(words)


def _fraction_words(frac: str) -> str:
    """„30” → „trzydzieści”, „05” → „zero pięć” (zera wiodące czytane osobno)."""
    stripped = frac.lstrip("0")
    zeros = ["zero"] * (len(frac) - len(stripped))
    return " ".join([*zeros, integer_words(int(stripped))] if stripped else zeros)


def _replace(match: re.Match[str]) -> str:
    whole_raw, frac, unit = match.groups()
    whole = int(re.sub(rf"[{_SPACES}]", "", whole_raw))
    unit_text = (unit or "").strip()
    if whole > _MAX or (frac and len(frac) > 6):
        return match.group()
    if unit_text in ("zł", "PLN"):
        if frac and len(frac) == 2:
            grosze = int(frac)
            if not grosze:
                return f"{integer_words(whole)} {_form(whole, 'złoty', 'złote', 'złotych')}"
            text = f"{integer_words(whole)} złotych"
            return f"{text} {integer_words(grosze)} {_form(grosze, 'grosz', 'grosze', 'groszy')}"
        if not frac:
            return f"{integer_words(whole)} {_form(whole, 'złoty', 'złote', 'złotych')}"
    text = integer_words(whole)
    if frac:
        text += f" przecinek {_fraction_words(frac)}"
    if unit_text == "%":
        text += " procent"
    elif unit_text:
        text += " złotych"
    return text


def spell_numbers(text: str) -> str:
    """Zamienia liczby, procenty i kwoty w tekście na słowa; daty, godziny i kody zostają."""
    return _NUMBER.sub(_replace, text)
