"""SB-attribution-via-prompt: „Na podstawie…” to wyłącznie instrukcja w prompcie modelu.

Kod niczego nie dokleja do odpowiedzi; sprawdzamy, że prompt zawiera instrukcję (czat i głos),
a kontekst dla modelu — tytuł i source_url dokumentu. Treści prefiksu generowanego przez model
nie weryfikujemy.
"""

import json
from typing import Any

import httpx
import pytest
from bot_core import gemini_live
from bot_core.answer import KnowledgeAnswerer
from bot_core.knowledge import Hit, SearchResult
from bot_core.openrouter import OpenRouterClient
from bot_core.ragger_client import safe_http_url

from .llm_mock import structured

URL = "https://bank.example/taryfa"
HIT = Hit("fees", "Taryfa opłat", "Wypłata kosztuje 10 złotych.", "s. 4", 1.0, url=URL)
MODEL_SENTENCE = "Wypłata kosztuje dziesięć złotych."


def _ask(channel: str, hit: Hit = HIT) -> tuple[dict[str, Any], Any]:
    requests: list[dict[str, Any]] = []

    def handle(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        requests.append(body)
        args = json.dumps({"sentences": [MODEL_SENTENCE], "sources": [0]})
        name = body["tool_choice"]["function"]["name"]
        message = {
            "tool_calls": [{"type": "function", "function": {"name": name, "arguments": args}}]
        }
        return httpx.Response(
            200,
            json={
                "choices": [{"finish_reason": "tool_calls", "message": message}],
                "usage": {"cost": 0.001},
            },
        )

    answerer = KnowledgeAnswerer(OpenRouterClient("synthetic", transport=structured(handle)))
    reply = answerer.answer(SearchResult("ok", [hit]), "opłaty", channel=channel)  # type: ignore[arg-type]
    return requests[0], reply


def test_system_prompt_instructs_attribution_formula() -> None:
    request, _ = _ask("text")
    system = request["messages"][0]["content"]
    assert "Na podstawie dokumentu" in system and "Jak podaje dokument" in system
    assert "nie musi być dosłowna" in system and "najwyżej 2" in system
    assert "skopiowany dokładnie z pola title" in system
    assert "small talku" in system and "operacjach bankowych" in system


def test_prompt_tells_chat_to_link_title_and_voice_to_skip_url() -> None:
    system = _ask("text")[0]["messages"][0]["content"]
    assert "link markdown" in system and "source_url" in system
    assert "bez adresu URL i bez cudzysłowów" not in system


def test_voice_prompt_forbids_source_attribution_and_asks_for_short_answer() -> None:
    """D-143: w głosie bez „Zgodnie z dokumentem…”; 2–3 krótkie zdania, pierwsze odpowiada."""
    system = _ask("voice")[0]["messages"][0]["content"]
    assert "Na podstawie dokumentu" not in system and "Przypisanie źródła" not in system
    assert "nie podawaj nazw dokumentów" in system and "zgodnie z dokumentem" in system
    assert "2–3 krótkie zdania" in system and "pierwsze odpowiada wprost" in system
    # D-138 zostaje: nie wprowadzaj w błąd, nie mieszaj produktów, opłaty mogą się różnić.
    assert "Nigdy nie mieszaj informacji między produktami" in system
    assert "opłaty mogą się różnić" in system


@pytest.mark.parametrize("channel", ["text", "voice"])
def test_context_gives_model_title_and_source_url(channel: str) -> None:
    request, _ = _ask(channel)
    doc = json.loads(request["messages"][1]["content"])["documents"][0]
    assert doc["title"] == "Taryfa opłat"
    assert doc["source_url"] == URL


def test_context_omits_source_url_when_absent() -> None:
    request, _ = _ask("text", Hit("fees", "Taryfa opłat", "Tekst.", "s. 4", 1.0))
    doc = json.loads(request["messages"][1]["content"])["documents"][0]
    assert "source_url" not in doc


@pytest.mark.parametrize("channel", ["text", "voice"])
def test_code_does_not_prepend_attribution(channel: str) -> None:
    _, reply = _ask(channel)
    assert reply.sentences[0] == MODEL_SENTENCE
    assert "attribution_links" not in (reply.knowledge_answer or {})


@pytest.mark.parametrize("bad", [None, "javascript:alert(1)", "https://bank.example/a b"])
def test_unsafe_source_url_is_dropped(bad: str | None) -> None:
    assert safe_http_url(bad) is None


def test_gemini_live_instruction_keeps_attribution_from_tool_answer() -> None:
    text = gemini_live.SYSTEM_INSTRUCTION
    assert "przypisania źródła" in text
