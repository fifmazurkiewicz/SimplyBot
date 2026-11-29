"""Matcher zgody: nigdy „tak, ale nie…” jako affirm (CORE-06 REV-01)."""

from __future__ import annotations

import pytest
from bot_core.flows.consent import classify_consent


@pytest.mark.parametrize(
    "text",
    [
        "tak",
        "tak proszę",
        "ok",
        "jasne",
        "pewnie",
        "potwierdzam",
        "yes",
        "tak, zastrzeż",
    ],
)
def test_clear_affirmations(text: str) -> None:
    assert classify_consent(text) == "affirm"


@pytest.mark.parametrize(
    "text",
    [
        "nie",
        "nie teraz",
        "anuluj",
        "stop",
        "odmawiam",
    ],
)
def test_clear_refusals(text: str) -> None:
    assert classify_consent(text) == "refuse"


@pytest.mark.parametrize(
    "text",
    [
        "tak, ale nie teraz",
        "ok nie rób tego",
        "tak nie wiem",
        "jasne że nie",
        "pewnie nie",
        "tak ale nie",
        "ok nie",
        "nie, tak",
        "może później zobaczymy",
        "tak?",  # po normalizacji → tak; akceptujemy jako affirm — osobno poniżej
    ],
)
def test_denial_or_hedge_never_affirm_except_bare_tak(text: str) -> None:
    if text.strip().rstrip("?").lower() == "tak":
        assert classify_consent(text) == "affirm"
        return
    assert classify_consent(text) != "affirm"
