"""D-150: głos odpowiada modelem lite, czat zostaje na 3.8 Flash; env może nadpisać."""

from typing import Any

import pytest
from bot_core.config import DEFAULT_VOICE_ANSWER_MODEL, Settings
from bot_core.knowledge import SearchResult
from bot_core.openrouter import MODEL

from .test_bot_core_answer import answerer
from .test_prompt_cache import HITS, OK


def _models(voice_model: str | None) -> dict[str, tuple[str, str]]:
    seen: dict[str, tuple[str, str]] = {}
    for channel in ("text", "voice"):
        requests: list[dict[str, Any]] = []
        model = answerer(OK, requests)
        model.voice_model = voice_model
        model.answer(SearchResult("ok", HITS), "pytanie", channel=channel)  # type: ignore[arg-type]
        seen[channel] = (requests[0]["model"], requests[0]["session_id"])
    return seen


def test_voice_uses_flash_lite_and_text_keeps_default_model() -> None:
    seen = _models(DEFAULT_VOICE_ANSWER_MODEL)

    assert DEFAULT_VOICE_ANSWER_MODEL == "google/gemini-3.5-flash-lite"
    assert seen["voice"][0] == "google/gemini-3.5-flash-lite"
    assert seen["text"][0] == MODEL == "google/gemini-3.8-flash"


def test_cache_route_differs_per_model_for_the_same_prompt() -> None:
    first = _models("google/gemini-3.5-flash-lite")["voice"][1]
    second = _models("anthropic/claude-haiku-5-5")["voice"][1]

    assert first != second


def test_voice_model_env_override_and_blank_means_default(monkeypatch: pytest.MonkeyPatch) -> None:
    assert Settings(_env_file=None).voice_answer_model == DEFAULT_VOICE_ANSWER_MODEL
    assert Settings(_env_file=None, voice_answer_model="  ").voice_answer_model == (
        DEFAULT_VOICE_ANSWER_MODEL
    )
    monkeypatch.setenv("BOT_CORE_VOICE_ANSWER_MODEL", "anthropic/claude-haiku-5-5")
    assert Settings(_env_file=None).voice_answer_model == "anthropic/claude-haiku-5-5"
