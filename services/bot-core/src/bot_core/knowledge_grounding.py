"""Fail-closed: salient query terms must appear in retrieved document text."""

from __future__ import annotations

import re
import unicodedata

from bot_core.knowledge import Hit

_WORD = re.compile(r"\w+", re.UNICODE)

_STOPWORDS = frozenset(
    {
        "a",
        "albo",
        "ani",
        "bez",
        "by",
        "byc",
        "czy",
        "co",
        "do",
        "gdy",
        "i",
        "ich",
        "ile",
        "jak",
        "jaka",
        "jaki",
        "jakie",
        "jest",
        "kiedy",
        "ktora",
        "ktore",
        "ktory",
        "lub",
        "moge",
        "moj",
        "na",
        "pesel",
        "nie",
        "o",
        "od",
        "oraz",
        "po",
        "przez",
        "przy",
        "sie",
        "ta",
        "te",
        "to",
        "tu",
        "w",
        "z",
        "za",
        "ze",
        "cena",
        "cene",
        "koszt",
        "kosztuje",
        "oplata",
        "oplaty",
        "oplate",
        "prowizja",
        "kwota",
        "przelew",
        "przelewu",
        "przelewy",
        "pytanie",
        "pytania",
        "bank",
        "banku",
        "rachunek",
        "konto",
        "koncie",
    }
)


def _normalize_term(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text.casefold().replace("ł", "l"))
    return "".join(c for c in folded if not unicodedata.combining(c))


def _terms(text: str) -> frozenset[str]:
    return frozenset(_normalize_term(m.group(0)) for m in _WORD.finditer(text))


def salient_query_terms(query: str) -> frozenset[str]:
    return frozenset(
        t
        for t in _terms(query)
        if len(t) >= 2 and not t.isdigit() and t not in _STOPWORDS
    )


def _term_in_corpus(term: str, corpus: str) -> bool:
    if term in corpus:
        return True
    # crude PL inflection for retrieval/classifier query variants (wyplaty vs wyplata).
    if term.endswith("y") and f"{term[:-1]}a" in corpus:
        return True
    if len(term) > 3 and term.endswith("u") and term[:-1] in corpus:
        return True
    return False


def hits_cover_query(query: str, hits: list[Hit]) -> bool:
    if not hits:
        return True
    required = salient_query_terms(query)
    if not required:
        return True
    corpus = _normalize_term(
        " ".join(f"{h.title} {h.text} {h.locator}" for h in hits)
    )
    return all(_term_in_corpus(term, corpus) for term in required)