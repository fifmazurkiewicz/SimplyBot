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


_MAX_COUNT = 99
_MIN_AMOUNT = Decimal(10)
_MAX_PERCENT = Decimal(100)


def _multipliers(evidence: set[Decimal], counts: set[Decimal]) -> set[Decimal]:
    ints = {n for n in counts if n == n.to_integral_value() and 2 <= n <= _MAX_COUNT}
    free = {e for e in evidence if e == e.to_integral_value() and 0 < e < _MAX_COUNT}
    return ints | {k - f for k in ints for f in free if k - f >= 1}


def _derived(evidence: set[Decimal], counts: set[Decimal]) -> set[Decimal]:
    """D-163: wynik prostego rachunku na stawkach z dokumentów.

    Mnożnik to liczba, którą podał klient („3 wypłaty”), pomniejszona ewentualnie o darmowy
    limit z dokumentu („pierwsze 5 gratis”). Wynik to iloczyn takiej krotności i stawki albo suma
    dwóch takich składników (stawka z dokumentu też jest składnikiem). Nic spoza tych działań.
    """
    mult = _multipliers(evidence, counts)
    terms = set(evidence) | {k * e for k in mult for e in evidence}
    # D-164: procent z kwoty podanej przez klienta („1,90% z 1 000 zł”) — krotność może być
    # pomniejszona o darmowy limit; z minimum z dokumentu („nie mniej niż 5 zł”) liczy się
    # większa z obu wartości, więc oba kandydaty są dozwolone, wynik zaokrąglony do groszy.
    amounts = {c for c in counts if c >= _MIN_AMOUNT}
    pct_base = amounts | {k * a for k in mult for a in amounts}
    percents = {e * b / 100 for e in evidence if 0 < e < _MAX_PERCENT for b in pct_base}
    percents |= {p.quantize(Decimal("0.01")) for p in percents}
    terms |= percents
    return terms | {a + b for a in terms for b in terms}


def ungrounded_numbers(
    sentences: Iterable[str],
    cited_texts: Iterable[str],
    source_urls: Iterable[str] = (),
    *,
    counts_from: str = "",
) -> set[Decimal]:
    """Liczby z odpowiedzi, których nie ma w cytowanych fragmentach.

    `counts_from`: wypowiedzi klienta; ich liczby służą tylko jako krotność rachunku na
    stawkach z dokumentów (nie są dowodem same dla siebie, poza samą krotnością w treści).
    """
    urls = tuple(source_urls)
    claimed: set[Decimal] = set()
    for sentence in sentences:
        claimed |= numbers_in(_LIST_NUMBER.sub(r"\1", _without_urls(sentence, urls)))
    evidence = _evidence(cited_texts)
    missing = claimed - evidence
    if missing and counts_from:
        counts = numbers_in(counts_from)
        derived = _derived(evidence, counts)
        results = missing & derived
        missing -= results
        # Krotność z pytania wraca w treści („3 × 10 zł”) tylko razem z wynikiem rachunku;
        # sama liczba z pytania („czy to 5 zł?”) nadal nie jest dowodem.
        if results:
            missing -= _multipliers(evidence, counts)
            # D-164: kwota klienta powtórzona obok wyniku („1 000 zł × 1,90% = 19 zł”).
            missing -= {c for c in counts if c >= _MIN_AMOUNT}
    return missing
