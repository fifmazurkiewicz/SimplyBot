"""F2: każda liczba w odpowiedzi musi wystąpić w cytowanych fragmentach (R-05).

LLM dostaje dokumenty i musi wskazać źródła, ale schemat nie zabrania mu dopisać
kwoty spoza nich. Ten strażnik jest deterministyczny: liczby z odpowiedzi
(cyfry w tekście, liczebniki słownie w głosie) porównujemy z liczbami
w tytułach i treści **cytowanych** trafień. Liczba z pytania rozmówcy nie jest
dowodem — „czy opłata to 5 zł?” nie może wrócić jako potwierdzenie.
Fałszywy alarm daje „nie wiem” (bezpieczna porażka), nigdy zmyśloną kwotę.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from decimal import Decimal, InvalidOperation

_DIGITS = re.compile(r"\d+(?:[   ]\d{3})*(?:[.,]\d+)?")
_WORD = re.compile(r"\w+")
# Cel linku markdown „[tytuł](url)” — adres, nie treść; UUID w URL nie jest kwotą.
_MD_LINK_TARGET = re.compile(r"(\]\()[^)\s]*(\))")
# D-154: numeracja listy Markdown („1. ”, „2) ” na początku wiersza) to nie liczba w treści.
_LIST_NUMBER = re.compile(r"(?m)^(\s*)\d{1,2}[.)](?=\s+\D)")
_FREE = re.compile(r"bezpłatn|bez opłat|darmow|nieodpłatn", re.IGNORECASE)


def _forms(value: int, *words: str) -> dict[str, int]:
    return dict.fromkeys(words, value)


_UNITS: dict[str, int] = {
    **_forms(0, "zero"),
    **_forms(1, "jeden", "jedna", "jedno", "jednego", "jednej", "jednym", "jedną"),
    **_forms(2, "dwa", "dwie", "dwóch", "dwu", "dwoma", "dwiema"),
    **_forms(3, "trzy", "trzech", "trzem", "trzema"),
    **_forms(4, "cztery", "czterech", "czterem", "czterema"),
    **_forms(5, "pięć", "pięciu", "pięcioma"),
    **_forms(6, "sześć", "sześciu", "sześcioma"),
    **_forms(7, "siedem", "siedmiu", "siedmioma"),
    **_forms(8, "osiem", "ośmiu", "ośmioma"),
    **_forms(9, "dziewięć", "dziewięciu", "dziewięcioma"),
    **_forms(10, "dziesięć", "dziesięciu"),
    **_forms(11, "jedenaście", "jedenastu"),
    **_forms(12, "dwanaście", "dwunastu"),
    **_forms(13, "trzynaście", "trzynastu"),
    **_forms(14, "czternaście", "czternastu"),
    **_forms(15, "piętnaście", "piętnastu"),
    **_forms(16, "szesnaście", "szesnastu"),
    **_forms(17, "siedemnaście", "siedemnastu"),
    **_forms(18, "osiemnaście", "osiemnastu"),
    **_forms(19, "dziewiętnaście", "dziewiętnastu"),
    **_forms(20, "dwadzieścia", "dwudziestu"),
    **_forms(30, "trzydzieści", "trzydziestu"),
    **_forms(40, "czterdzieści", "czterdziestu"),
    **_forms(50, "pięćdziesiąt", "pięćdziesięciu"),
    **_forms(60, "sześćdziesiąt", "sześćdziesięciu"),
    **_forms(70, "siedemdziesiąt", "siedemdziesięciu"),
    **_forms(80, "osiemdziesiąt", "osiemdziesięciu"),
    **_forms(90, "dziewięćdziesiąt", "dziewięćdziesięciu"),
    **_forms(100, "sto", "stu"),
    **_forms(200, "dwieście", "dwustu"),
    **_forms(300, "trzysta", "trzystu"),
    **_forms(400, "czterysta", "czterystu"),
    **_forms(500, "pięćset", "pięciuset"),
    **_forms(600, "sześćset", "sześciuset"),
    **_forms(700, "siedemset", "siedmiuset"),
    **_forms(800, "osiemset", "ośmiuset"),
    **_forms(900, "dziewięćset", "dziewięciuset"),
}
_THOUSAND = frozenset({"tysiąc", "tysiące", "tysięcy", "tysiąca", "tysiącem"})
_POINT = "przecinek"
# Samotne „jeden/jedna” to zwykle zaimek („jedna z opcji”), nie kwota.
_ONE_WORDS = frozenset(w for w, v in _UNITS.items() if v == 1)


def _decimal(raw: str) -> Decimal | None:
    try:
        return Decimal(re.sub(r"[   ]", "", raw).replace(",", "."))
    except InvalidOperation:
        return None


def _digit_numbers(text: str) -> set[Decimal]:
    return {n for raw in _DIGITS.findall(text) if (n := _decimal(raw)) is not None}


def _word_numbers(text: str) -> set[Decimal]:
    found: set[Decimal] = set()
    words = [w.casefold() for w in _WORD.findall(text)]
    i = 0
    while i < len(words):
        if words[i] not in _UNITS and words[i] not in _THOUSAND:
            i += 1
            continue
        start = i
        total = current = 0
        while i < len(words) and (words[i] in _UNITS or words[i] in _THOUSAND):
            if words[i] in _THOUSAND:
                total += (current or 1) * 1000
                current = 0
            else:
                current += _UNITS[words[i]]
            i += 1
        value = Decimal(total + current)
        if i + 1 < len(words) and words[i] == _POINT and words[i + 1] in _UNITS:
            i += 1
            fraction = 0
            while i < len(words) and words[i] in _UNITS:
                fraction += _UNITS[words[i]]
                i += 1
            value += Decimal(fraction) / Decimal(10) ** len(str(fraction))
        if i - start == 1 and words[start] in _ONE_WORDS:
            continue
        found.add(value)
    return found


def numbers_in(text: str) -> set[Decimal]:
    return _digit_numbers(text) | _word_numbers(text)


def _evidence(texts: Iterable[str]) -> set[Decimal]:
    evidence: set[Decimal] = set()
    for text in texts:
        for number in numbers_in(text):
            evidence.add(number)
            # „10,50 zł” bywa czytane „dziesięć złotych pięćdziesiąt groszy”.
            whole, _, frac = format(number, "f").partition(".")
            evidence.add(Decimal(whole))
            if frac:
                evidence.add(Decimal(frac))
        if _FREE.search(text):
            evidence.add(Decimal(0))
    return evidence


def _without_urls(sentence: str, source_urls: Iterable[str]) -> str:
    """Zdanie bez celów linków markdown i bez URL-i źródeł z kontekstu (SB-grounding-url)."""
    sentence = _MD_LINK_TARGET.sub(r"\1\2", sentence)
    for url in sorted({u for u in source_urls if u}, key=len, reverse=True):
        sentence = sentence.replace(url, " ")
    return sentence


def ungrounded_numbers(
    sentences: Iterable[str],
    cited_texts: Iterable[str],
    source_urls: Iterable[str] = (),
) -> set[Decimal]:
    """Liczby z odpowiedzi, których nie ma w cytowanych fragmentach."""
    urls = tuple(source_urls)
    claimed: set[Decimal] = set()
    for sentence in sentences:
        claimed |= numbers_in(_LIST_NUMBER.sub(r"\1", _without_urls(sentence, urls)))
    return claimed - _evidence(cited_texts)
