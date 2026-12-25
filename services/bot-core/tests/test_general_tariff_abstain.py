"""Regresja z rozmowy 459bdc5f (2026-12-23): ogólna taryfa w dokumentach, a odpowiedź pusta.

Model sam pomija „myślenie” i wtedy odmawia, gdy obok taryfy leżą dokumenty innych produktów.
Zachowania modelu nie da się odtworzyć bez płatnego wywołania, więc sprawdzamy instrukcję,
która w pomiarze to ograniczyła, oraz ostrzeżenie o za krótkim limicie tury głosowej.
"""

import logging

import pytest
from bot_core.config import Settings, check_startup

from .llm_mock import system_text
from .test_answer_attribution import _ask


@pytest.mark.parametrize("channel", ["text", "voice"])
def test_answerer_is_told_to_check_every_document_before_abstaining(channel: str) -> None:
    system = system_text(_ask(channel)[0])

    assert "Zanim zwrócisz puste sentences, przejrzyj po kolei każdy dokument" in system
    assert "ich obecność nie jest powodem do odmowy" in system


@pytest.mark.parametrize(("limit_s", "warned"), [(12.0, True), (30.0, False)])
def test_startup_warns_when_voice_turn_limit_is_too_short(
    limit_s: float, warned: bool, caplog: pytest.LogCaptureFixture
) -> None:
    settings = Settings(_env_file=None, timeout_first_sentence_s=limit_s, knowledge_client="fake")

    with caplog.at_level(logging.WARNING, logger="bot_core.config"):
        check_startup(settings)

    assert ("voice answers may time out" in caplog.text) is warned
