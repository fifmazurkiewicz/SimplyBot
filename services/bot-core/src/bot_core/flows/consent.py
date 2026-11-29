"""Deterministyczny matcher zgody/odmowy (S1, bez LLM; ADR 0001 §4)."""

from __future__ import annotations

import re
import unicodedata
from typing import Literal

Consent = Literal["affirm", "refuse", "unclear"]

_WORD = re.compile(r"[a-z0-9ąćęłńóśźż]+", re.IGNORECASE)

# Całe wypowiedzi / frazy uznawane za zgodę (po normalizacji).
_AFFIRM = frozenset(
    {
        "tak",
        "tak prosze",
        "tak proszę",
        "zgadzam sie",
        "zgadzam się",
        "potwierdzam",
        "potwierdzam to",
        "rob to",
        "rób to",
        "ok",
        "okay",
        "jasne",
        "pewnie",
        "yes",
        "y",
    }
)

_REFUSE = frozenset(
    {
        "nie",
        "nie chce",
        "nie chcę",
        "nie teraz",
        "anuluj",
        "anuluję",
        "stop",
        "rezygnuje",
        "rezygnuję",
        "odmawiam",
        "no",
        "n",
    }
)

# Tokeny zaprzeczenia — wypowiedź z takim tokenem nigdy nie jest affirm (REV-01).
_DENIAL_TOKENS = frozenset(
    {
        "nie",
        "nigdy",
        "anuluj",
        "anuluje",
        "anuluję",
        "stop",
        "czekaj",
        "rezygnuje",
        "rezygnuję",
        "odmawiam",
        "n",
    }
)

_AFFIRM_STARTERS = frozenset({"tak", "yes", "ok", "okay", "jasne", "pewnie"})
_AFFIRM_FILLERS = frozenset(
    {
        "prosze",
        "proszę",
        "zastrzez",
        "zastrzeż",
        "to",
        "rob",
        "rób",
        "potwierdzam",
        "tez",
        "też",
        "dobrze",
    }
)
_REFUSE_STARTERS = frozenset({"nie", "anuluj", "stop", "no", "n"})
_REFUSE_FILLERS = frozenset(
    {
        "chce",
        "chcę",
        "teraz",
        "dziekuje",
        "dziękuję",
        "prosze",
        "proszę",
        "tego",
        "robic",
        "robić",
    }
)


def classify_consent(text: str) -> Consent:
    normalized = _normalize(text)
    if not normalized:
        return "unclear"
    words = _WORD.findall(normalized)
    has_denial = any(w in _DENIAL_TOKENS for w in words)

    if normalized in _AFFIRM and not has_denial:
        return "affirm"
    if normalized in _REFUSE:
        return "refuse"

    # Prefiks zgody + jawna lista wypełniaczy (bez heurystyki „pierwsze słowo”).
    if words and words[0] in _AFFIRM_STARTERS:
        rest = words[1:]
        if has_denial:
            return "unclear"
        if rest and all(w in _AFFIRM_FILLERS for w in rest):
            return "affirm"
        if not rest:
            return "affirm"

    if words and words[0] in _REFUSE_STARTERS:
        rest = words[1:]
        if not rest or all(w in _REFUSE_FILLERS for w in rest):
            return "refuse"

    if has_denial:
        return "unclear"
    return "unclear"


def _normalize(text: str) -> str:
    folded = unicodedata.normalize("NFKC", text).strip().lower()
    folded = re.sub(r"[^\w\sąćęłńóśźż]", " ", folded, flags=re.IGNORECASE)
    return " ".join(folded.split())
