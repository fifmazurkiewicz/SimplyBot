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


def classify_consent(text: str) -> Consent:
    normalized = _normalize(text)
    if not normalized:
        return "unclear"
    if normalized in _AFFIRM:
        return "affirm"
    if normalized in _REFUSE:
        return "refuse"
    # Pojedyncze słowo kluczowe na początku krótkiej wypowiedzi.
    words = _WORD.findall(normalized)
    if len(words) <= 4 and words:
        if words[0] in {"tak", "yes", "ok", "jasne", "pewnie"}:
            return "affirm"
        if words[0] in {"nie", "no", "anuluj", "stop"}:
            return "refuse"
    return "unclear"


def _normalize(text: str) -> str:
    folded = unicodedata.normalize("NFKC", text).strip().lower()
    folded = re.sub(r"[^\w\sąćęłńóśźż]", " ", folded, flags=re.IGNORECASE)
    return " ".join(folded.split())
