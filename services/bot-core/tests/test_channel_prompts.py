"""Oddzielne prompty text/voice + brak voice-only clarify na kanale text."""

from __future__ import annotations

import json
from typing import Any

import httpx
from bot_core.answer import KnowledgeAnswerer
from bot_core.knowledge import Hit, SearchResult
from bot_core.openrouter import OpenRouterClient
from bot_core.prompts import ANSWER_TEXT, ANSWER_VOICE, with_answer_rules
from bot_core.responder import VOICE_ONLY_CLARIFY, clarify_unclear

from .llm_mock import structured

HIT = Hit("fees", "Taryfa opłat", "Wypłata kosztuje 10 złotych.", "§ 4", 1)


def _answerer(requests: list[dict[str, Any]]) -> KnowledgeAnswerer:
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

    return KnowledgeAnswerer(OpenRouterClient("synthetic", transport=structured(handle)))


def test_text_and_voice_answer_prompts_differ() -> None:
    assert ANSWER_TEXT != ANSWER_VOICE
    assert "czacie tekstowym" in ANSWER_TEXT
    assert "nie dosłyszałem" in ANSWER_TEXT.lower()  # zakaz w instrukcji text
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


def test_text_clarify_never_uses_voice_only_line() -> None:
    text = clarify_unclear(channel="text")
    voice = clarify_unclear(channel="voice")
    joined_text = " ".join(text.sentences)
    joined_voice = " ".join(voice.sentences)
    assert VOICE_ONLY_CLARIFY not in joined_text
    assert "dosłyszałem" not in joined_text.lower()
    assert VOICE_ONLY_CLARIFY in joined_voice
    assert "doprecyzować" in joined_text.lower() or "zrozumiałem" in joined_text.lower()
