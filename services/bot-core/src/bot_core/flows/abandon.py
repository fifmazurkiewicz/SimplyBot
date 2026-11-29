"""Jawne anulowanie / zmiana tematu w aktywnym flow (CORE-05 REV-01, ADR 0001 §4)."""

from __future__ import annotations

import re
import unicodedata

from bot_core.flows.consent import classify_consent

# Frazy zmiany tematu / porzucenia (po normalizacji); nie łapią zwykłych pytań wiedzowych.
_TOPIC_CHANGE = frozenset(
    {
        "inne pytanie",
        "zmieniam temat",
        "zmiana tematu",
        "zmien temat",
        "co innego",
        "o cos innego",
        "o coś innego",
        "porzuc",
        "porzuć",
        "odpuszczam",
        "nie chce kontynuowac",
        "nie chcę kontynuować",
        "nie chcę tego",
        "nie chce tego",
        # U-3 (verification CORE-05): jawne porzucenie bez fałszywego commit.
        "nie chce zastrzegac",
        "nie chcę zastrzegać",
        "wroc do menu",
        "wróć do menu",
        "cofnij",
        "zapomnij",
    }
)


def wants_abandon(text: str) -> bool:
    """True gdy użytkownik odmawia albo jawnie zmienia temat / porzuca flow."""
    if classify_consent(text) == "refuse":
        return True
    normalized = _normalize(text)
    if not normalized:
        return False
    if normalized in _TOPIC_CHANGE:
        return True
    return any(phrase in normalized for phrase in _TOPIC_CHANGE)


def _normalize(text: str) -> str:
    folded = unicodedata.normalize("NFKC", text).strip().lower()
    folded = re.sub(r"[^\w\sąćęłńóśźż]", " ", folded, flags=re.IGNORECASE)
    return " ".join(folded.split())
