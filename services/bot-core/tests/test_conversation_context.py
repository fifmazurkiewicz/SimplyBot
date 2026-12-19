"""D-112. Dialog tekstowy i oba wejścia głosowe, z syntetycznym dostawcą."""

import dataclasses
import json
from pathlib import Path
from typing import Any, Literal

import httpx
import pytest
from bot_core.llm_classifier import LLMClassifier
from bot_core.openrouter import OpenRouterClient

from .test_bot_core_classifier import arguments, tool_response
from .test_dialog_context import Dialog
from .test_voice_live import _client, _start


def provider(seen: list[str]) -> LLMClassifier:
    def handle(request: httpx.Request) -> httpx.Response:
        messages = json.loads(request.content)["messages"]
        message = messages[-1]["content"]
        seen.append(message)
        history, _, current = message.rpartition("Ostatnia wypowiedź klienta:\n")
        lower = current.lower()
        confidence = 0.95
        slots = {}
        if "przegląd" in lower:
            intent, confidence = "out_of_scope", 0.55
        elif "dostępne" in lower:
            intent = "product_catalog" if "produktu" in history else "unclear"
        elif lower == "a sam blik?" and "przelew" not in history:
            intent = "unclear"
        else:
            intent = "fees_question"
            slots = {"fee_topic": "atm" if "bankomat" in lower else "transfer"}
        args = arguments(intents=[intent], slots=slots, confidence=confidence)
        return httpx.Response(200, json=tool_response(args))

    return LLMClassifier(OpenRouterClient("synthetic", transport=httpx.MockTransport(handle)))


@pytest.mark.parametrize("channel", ["text", "voice"])
def test_atm_catalog_then_product_resumes_original_fee(channel: Literal["text", "voice"]) -> None:
    dialog = Dialog()
    dialog.conv.channel = channel
    dialog.deps = dataclasses.replace(dialog.deps, classifier=provider([]), answerer=None)
    assert "produktu" in dialog.say("ile kosztuje wypłata z bankomatu?")
    listing = dialog.say("a jakie są dostępne?")
    assert "PKO Konto za Zero" in listing and listing.endswith("?")
    assert ("i inne" in listing) == (channel == "voice")
    assert dialog.knowledge.queries == []
    dialog.say("A może Konto za Zero?")
    assert dialog.knowledge.queries  # pierwsze to zapytanie z pytania klienta
    assert "bankomatu" in dialog.knowledge.queries[0]
    assert dialog.conv.product_id == "pko_konto_za_zero"


def _primary(queries: list[str]) -> list[str]:
    """Bez drugiego, allowlistowego wyszukiwania („Opłata za …”) po braku dowodu opłaty."""
    return [q for q in queries if not q.startswith("Opłata za")]


def test_blik_followup_uses_redacted_history_on_provider_wire() -> None:
    dialog = Dialog()
    seen: list[str] = []
    dialog.deps = dataclasses.replace(dialog.deps, classifier=provider(seen))
    dialog.say("Ile kosztuje przelew BLIK z Konta za Zero? test@example.org")
    dialog.say("a sam blik?")
    assert "przelew BLIK" in seen[-1] and "[email]" in seen[-1]
    assert seen[-1].endswith("a sam blik?")
    assert len(_primary(dialog.knowledge.queries)) == 2
    assert all("test@example.org" not in text for text in seen + dialog.knowledge.queries)


def test_current_product_replaces_previous_product_in_ragger_query() -> None:
    dialog = Dialog()
    dialog.deps = dataclasses.replace(dialog.deps, classifier=provider([]))
    dialog.say("Mam Konto za Zero. Ile kosztuje prowadzenie konta?")
    dialog.say("A ile kosztuje prowadzenie Konta Aurum?")
    assert len(_primary(dialog.knowledge.queries)) == 2
    assert "Aurum" in dialog.knowledge.queries[-1]
    assert "Zero" not in dialog.knowledge.queries[-1]


def test_live_ask_recovers_stt_and_keeps_fee_across_two_catalog_questions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = _client(tmp_path, monkeypatch)
    cid = _start(client)["conversation_id"]
    state = client.app.state  # type: ignore[attr-defined]
    state.turn_deps = dataclasses.replace(state.turn_deps, classifier=provider([]), answerer=None)

    def ask(text: str) -> dict[str, Any]:
        response = client.post(f"/v1/live/{cid}/ask", json={"query": text})
        assert response.status_code == 200
        body: dict[str, Any] = response.json()
        return body

    assert ask("Ile kosztuje przegląd?")["answer"] == "Czy chodziło o przelew?"
    assert ask("Ile kosztuje przelew?")["clarification_needed"]
    for question in ("Jakie są dostępne?", "Jakie są dostępne produkty?"):
        result = ask(question)
        assert result["clarification_needed"] and "i inne" in result["answer"]
    ask("Konto za Zero")
    assert state.store.get(cid).product_id == "pko_konto_za_zero"


@pytest.mark.parametrize("count", [0, 1, 5])
def test_history_window_counts_completed_exchanges_without_live_duplicates(count: int) -> None:
    dialog = Dialog()
    seen: list[str] = []
    settings = dialog.deps.settings.model_copy(update={"classifier_history_turns": count})
    dialog.deps = dataclasses.replace(dialog.deps, settings=settings, classifier=provider(seen))
    for n in range(7):
        dialog.conv.add_stored_turn("user", f"pytanie {n}")
        dialog.conv.add_stored_turn("bot", f"odpowiedź {n}")
        dialog.conv.add_stored_turn("bot", "duplikat Gemini", intent="live_speech")
    dialog.say("a sam blik?")
    for n in range(7):
        assert (f"pytanie {n}" in seen[-1]) == (n >= 7 - count)
        assert (f"odpowiedź {n}" in seen[-1]) == (n >= 7 - count)
    assert "duplikat" not in seen[-1]


def test_chained_voice_accepts_confirmation_of_misheard_fee_question() -> None:
    dialog = Dialog()
    dialog.conv.channel = "voice"
    dialog.deps = dataclasses.replace(dialog.deps, classifier=provider([]), answerer=None)
    assert dialog.say("Ile kosztuje przegląd?") == "Czy chodziło o przelew?"
    assert "produktu" in dialog.say("tak")
    dialog.say("Mam Konto za Zero")
    assert dialog.knowledge.queries  # pierwsze to zapytanie z pytania klienta
    assert "przelew" in dialog.knowledge.queries[0]


def test_m1_atm_outside_eea_waits_for_product_before_first_search() -> None:
    dialog = Dialog()
    dialog.deps = dataclasses.replace(dialog.deps, classifier=provider([]))
    dialog.say("Jaka jest opłata za wypłatę z bankomatu poza Europejskim Obszarem Gospodarczym?")
    assert dialog.knowledge.queries == []
    dialog.say("Konto za Zero")
    assert dialog.knowledge.queries  # pierwsze to zapytanie z pytania klienta
    assert "poza Europejskim Obszarem Gospodarczym" in dialog.knowledge.queries[0]


def test_correctly_transcribed_transfer_does_not_repeat_stt_confirmation() -> None:
    from bot_core.classifier import Classification

    class Uncertain:
        def classify(self, text: str) -> Classification:
            return Classification(intent="unclear", route="meta", confidence=0.4)

    dialog = Dialog()
    dialog.conv.channel = "voice"
    dialog.deps = dataclasses.replace(dialog.deps, classifier=Uncertain())
    assert dialog.say("Ile kosztuje przegląd?") == "Czy chodziło o przelew?"
    assert "Czy chodziło o przelew?" not in dialog.say("tak")
