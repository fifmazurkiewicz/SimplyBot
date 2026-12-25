"""Oddzielne prompty text/voice + ładowanie z DB + brak voice-only clarify na text."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
from bot_core.answer import KnowledgeAnswerer
from bot_core.app_settings import AppSettingsStore
from bot_core.conversations import Channel
from bot_core.knowledge import Hit, SearchResult
from bot_core.openrouter import OpenRouterClient
from bot_core.prompts import ANSWER_TEXT, ANSWER_VOICE, with_answer_rules
from bot_core.responder import VOICE_ONLY_CLARIFY, clarify_unclear

from .llm_mock import structured

HIT = Hit("fees", "Taryfa opłat", "Wypłata kosztuje 10 złotych.", "§ 4", 1)


def _answerer(
    requests: list[dict[str, Any]],
    *,
    prompt_lookup: Callable[[Channel], str] | None = None,
    text_prompt: str | None = None,
    voice_prompt: str | None = None,
) -> KnowledgeAnswerer:
    def handle(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        requests.append(body)
        name = body["tool_choice"]["function"]["name"]
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "tool_calls",
                        "message": {
                            "tool_calls": [
                                {
                                    "type": "function",
                                    "function": {
                                        "name": name,
                                        "arguments": json.dumps(
                                            {
                                                "sentences": ["Wypłata kosztuje dziesięć złotych."],
                                                "sources": [0],
                                            }
                                        ),
                                    },
                                }
                            ]
                        },
                    }
                ],
                "usage": {"cost": 0.001},
            },
        )

    return KnowledgeAnswerer(
        OpenRouterClient("synthetic", transport=structured(handle)),
        prompt_lookup=prompt_lookup,
        text_prompt=text_prompt,
        voice_prompt=voice_prompt,
    )


def test_text_and_voice_answer_prompts_differ() -> None:
    assert ANSWER_TEXT != ANSWER_VOICE
    assert "czacie tekstowym" in ANSWER_TEXT
    assert "nie dosłyszałem" in ANSWER_TEXT.lower()
    assert "głosowym" in ANSWER_VOICE or "IVR" in ANSWER_VOICE
    assert "słownie" in ANSWER_VOICE


def test_answerer_sends_channel_specific_system_prompt() -> None:
    requests: list[dict[str, Any]] = []
    model = _answerer(requests)
    assert model.prompt_for("text") == ANSWER_TEXT
    assert model.prompt_for("voice") == ANSWER_VOICE
    model.answer(SearchResult("ok", [HIT]), "opłaty", channel="text")
    model.answer(SearchResult("ok", [HIT]), "opłaty", channel="voice")
    assert requests[0]["messages"][0]["content"] == with_answer_rules(ANSWER_TEXT, "text")
    assert requests[1]["messages"][0]["content"] == with_answer_rules(ANSWER_VOICE, "voice")
    assert requests[0]["messages"][0]["content"] != requests[1]["messages"][0]["content"]


def test_answerer_loads_custom_prompt_from_store(tmp_path: Path) -> None:
    store = AppSettingsStore(str(tmp_path / "accounts.sqlite"))
    store.set_prompt("text", "CUSTOM TEXT PROMPT dla czatu.")
    store.set_prompt("voice", "CUSTOM VOICE PROMPT dla IVR.")
    requests: list[dict[str, Any]] = []
    model = _answerer(
        requests,
        prompt_lookup=lambda channel: store.get_prompt(channel)[0],
    )
    model.answer(SearchResult("ok", [HIT]), "opłaty", channel="text")
    model.answer(SearchResult("ok", [HIT]), "opłaty", channel="voice")
    assert requests[0]["messages"][0]["content"] == with_answer_rules(
        "CUSTOM TEXT PROMPT dla czatu.", "text"
    )
    assert requests[1]["messages"][0]["content"] == with_answer_rules(
        "CUSTOM VOICE PROMPT dla IVR.", "voice"
    )


def test_store_falls_back_to_packaged_defaults(tmp_path: Path) -> None:
    store = AppSettingsStore(str(tmp_path / "accounts.sqlite"))
    text, text_custom = store.get_prompt("text")
    voice, voice_custom = store.get_prompt("voice")
    assert text == ANSWER_TEXT and not text_custom
    assert voice == ANSWER_VOICE and not voice_custom
    store.set_prompt("text", "Nadpisany text.")
    store.reset_prompt("text")
    text2, custom2 = store.get_prompt("text")
    assert text2 == ANSWER_TEXT and not custom2


def test_text_clarify_never_uses_voice_only_line() -> None:
    text = clarify_unclear(channel="text")
    voice = clarify_unclear(channel="voice")
    joined_text = " ".join(text.sentences)
    joined_voice = " ".join(voice.sentences)
    assert VOICE_ONLY_CLARIFY not in joined_text
    assert "dosłyszałem" not in joined_text.lower()
    assert VOICE_ONLY_CLARIFY in joined_voice
    assert "doprecyzować" in joined_text.lower() or "zrozumiałem" in joined_text.lower()
