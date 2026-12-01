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
        t for t in _terms(query) if len(t) >= 2 and not t.isdigit() and t not in _STOPWORDS
    )


def _evidence_tokens(raw: str) -> frozenset[str]:
    return frozenset(_normalize_term(m.group(0)) for m in _WORD.finditer(raw))


def _levenshtein_at_most_one(a: str, b: str) -> bool:
    if a == b:
        return True
    la, lb = len(a), len(b)
    if abs(la - lb) > 1:
        return False
    if la < lb:
        a, b = b, a
        la, lb = lb, la
    i = j = edits = 0
    while i < la and j < lb:
        if a[i] == b[j]:
            i += 1
            j += 1
        elif edits:
            return False
        elif la == lb:
            edits = 1
            i += 1
            j += 1
        elif la > lb:
            edits = 1
            i += 1
        else:
            edits = 1
            j += 1
    return True


def _term_in_corpus(term: str, corpus: str, evidence_tokens: frozenset[str]) -> bool:
    # crude PL inflection for retrieval/classifier query variants (wyplaty vs wyplata).
    if (
        term in corpus
        or (term.endswith("y") and f"{term[:-1]}a" in corpus)
        or (len(term) > 3 and term.endswith("u") and term[:-1] in corpus)
    ):
        return True
    if len(term) < 4:
        return False
    return any(_levenshtein_at_most_one(term, tok) for tok in evidence_tokens)


def hits_cover_query(query: str, hits: list[Hit]) -> bool:
    if not hits:
        return True
    required = salient_query_terms(query)
    if not required:
        return True
    raw = " ".join(f"{h.title} {h.text} {h.locator}" for h in hits)
    corpus = _normalize_term(raw)
    tokens = _evidence_tokens(raw)
    return all(_term_in_corpus(term, corpus, tokens) for term in required)
