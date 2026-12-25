"""D-110: zapytanie do Raggera z pytania klienta (query rewrite), PII, fallback, ślad Debug."""

from __future__ import annotations

import asyncio
import dataclasses
import json
import time
from collections.abc import Sequence
from typing import Any

import httpx
import pytest
from bot_core import products
from bot_core.config import Settings
from bot_core.conversations import Conversation
from bot_core.escalation.store import EscalationStore
from bot_core.openrouter import OpenRouterClient
from bot_core.query_rewrite import QueryRewriter
from bot_core.turns import TurnDeps, run_turn

from .decisions_fake import classified
from .test_bot_core_classifier import tool_response
from .test_h1_toipa_parity import (
    EXPRESS,
    EXPRESS_04,
    FX_INTELIGO,
    FX_JUNIOR,
    FX_ROR,
    PROWADZENIE_ROR,
    SEPA,
    Ragger,
    Recorder,
    Scripted,
)

KZ = products.PRODUCTS["pko_konto_za_zero"]


def _rewriter(output: Any, seen: list[dict[str, Any]] | None = None, **kw: Any) -> QueryRewriter:
    def handle(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        if seen is not None:
            seen.append(payload)
        body = tool_response({"query": output})
        body["choices"][0]["message"]["tool_calls"][0]["function"]["name"] = "rewrite_query"
        return httpx.Response(200, json=body)

    client = OpenRouterClient("synthetic-key", transport=httpx.MockTransport(handle))
    return QueryRewriter(client, **kw)


class FakeRewriter:
    """Podwójnik rewritera: odpowiedzi wg pytania; zapisuje kontekst i produkt."""

    timeout_s = 1.5
    model = ""

    def __init__(self, mapping: dict[str, str] | None = None, *, delay: float = 0.0) -> None:
        self.mapping = mapping or {}
        self.delay = delay
        self.calls: list[tuple[str, list[tuple[str, str]], str | None]] = []

    def rewrite_checked(
        self, question: str, context: Sequence[tuple[str, str]], product: products.Product | None
    ) -> tuple[str | None, str | None]:
        self.calls.append((question, list(context), product.product_id if product else None))
        if self.delay:
            time.sleep(self.delay)
        out = self.mapping.get(question.lower())
        return (out, None) if out else (None, "invalid_output")


def _conversation(product_id: str | None = None) -> Conversation:
    conversation = Conversation("qr", "text", "persona", None, owner_account_id="owner")
    conversation.product_id = product_id
    return conversation


def _say(
    conversation: Conversation,
    text: str,
    ragger: Ragger,
    recorder: Recorder,
    rewriter: Any,
    fee_topic: str,
    *,
    timeout_s: float | None = None,
) -> tuple[str, Any]:
    classification = classified(text, "fees_question")
    classification = dataclasses.replace(
        classification, slots={**classification.slots, "fee_topic": fee_topic}
    )
    settings = Settings(_env_file=None, environment="test", classifier_backend="stub")
    deps = TurnDeps(
        settings=settings,
        classifier=Scripted(classification),
        knowledge=ragger,
        escalation_store=EscalationStore(),
        answerer=recorder,  # type: ignore[arg-type]
        query_rewriter=rewriter,
    )

    async def go() -> list[Any]:
        return [e async for e in run_turn(conversation, text, deps)]

    events = asyncio.run(go())
    said = " ".join(e.text or "" for e in events if e.kind == "sentence")
    # Ślad Debug zapisany przy turze bota (to, co widzi zakładka Debug).
    debug = conversation.turns[-1].debug_trace or {}
    return said, debug.get("query_rewrite")


# --- QueryRewriter (model, walidacja, PII) -----------------------------------------------------


def test_model_sees_redacted_question_context_and_session_product_only() -> None:
    seen: list[dict[str, Any]] = []
    rewriter = _rewriter("Ile kosztuje przelew BLIK w PKO Konto za Zero?", seen)
    query, reason = rewriter.rewrite_checked(
        "a ile sam blik? mój pesel 44051401359",
        [("user", "ile kosztuje przelew?"), ("bot", "Przelew krajowy kosztuje 0 zł.")],
        KZ,
    )
    assert (query, reason) == ("Ile kosztuje przelew BLIK w PKO Konto za Zero?", None)
    payload = seen[0]
    sent = json.dumps(payload, ensure_ascii=False)
    assert "44051401359" not in sent and "[pesel]" in sent
    assert "Produkt sesji: PKO Konto za Zero" in sent and "ile kosztuje przelew?" in sent
    assert payload["reasoning"] == {"effort": "minimal"}
    assert payload["tool_choice"]["function"]["name"] == "rewrite_query"


def test_prompt_makes_session_product_a_hint_for_general_questions_only() -> None:
    # Ślad 459bdc5f…: „e-bilety”, „przypomnienie o przelewie”, „SEPA” dostały produkt sesji.
    from bot_core.query_rewrite import PROMPT

    assert "tylko podpowiedź" in PROMPT
    for general in ("e-bilety", "BLIK", "przypomnienie o przelewie", "SEPA"):
        assert general in PROMPT
    assert "NIE dodawaj" in PROMPT


def test_configured_model_is_sent_to_the_provider() -> None:
    seen: list[dict[str, Any]] = []
    rewriter = _rewriter("Ile kosztuje przelew BLIK?", seen, model="anthropic/claude-haiku-5-5")
    rewriter.rewrite_checked("blik", [], None)
    assert seen[0]["model"] == "anthropic/claude-haiku-5-5"


@pytest.mark.parametrize(
    "leak",
    [
        "Ile kosztuje przelew na numer 44051401359?",
        "Czy mogę zapłacić 600 700 800 BLIK-iem?",
        "Opłata dla 12 3456 7890 1234 5678 9012 3456 78?",
        "Opłata dla jan@example.com",
    ],
)
def test_pii_produced_by_the_model_is_rejected_before_the_ragger(leak: str) -> None:
    assert _rewriter(leak).rewrite_checked("ile kosztuje przelew", [], None) == (
        None,
        "pii_in_rewrite",
    )


def test_model_may_not_invent_a_product_the_client_never_named() -> None:
    rewriter = _rewriter("Ile kosztuje przelew w PKO Konto dla Młodych?")
    assert rewriter.rewrite_checked("ile kosztuje przelew", [], None) == (None, "invented_product")
    # Tylko produkt z sesji (D-106) jest dozwolony; produkt z wcześniejszej tury już nie
    # (golden20: pytanie o SEPA po rozmowie o karcie dostawało „karty kredytowej Mastercard”).
    ok = _rewriter("Ile kosztuje przelew w PKO Konto za Zero?")
    assert ok.rewrite_checked("ile kosztuje przelew", [], KZ)[0] is not None
    assert ok.rewrite_checked("ile kosztuje przelew", [("user", "mam konto za zero")], None) == (
        None,
        "invented_product",
    )


@pytest.mark.parametrize("bad", ["", "  ", "12345", "x" * 400, 7, None])
def test_invalid_model_output_falls_back(bad: Any) -> None:
    assert _rewriter(bad).rewrite_checked("ile kosztuje przelew", [], None)[0] is None


def test_provider_error_is_a_fallback_not_an_exception() -> None:
    client = OpenRouterClient(
        "synthetic-key", transport=httpx.MockTransport(lambda _r: httpx.Response(500))
    )
    assert QueryRewriter(client).rewrite_checked("ile kosztuje przelew", [], None) == (
        None,
        "provider_error:500",
    )


# --- tura: BLIK + Konto za Zero (wieloturowo), G1/G2 ---------------------------------------------


def test_blik_follow_up_uses_the_rewrite_with_context_and_answerer_gets_the_client_question() -> (
    None
):
    ragger, recorder, conversation = Ragger([PROWADZENIE_ROR]), Recorder(), _conversation()
    rewriter = FakeRewriter(
        {
            "ile kosztuje przelew blik w koncie za zero?": (
                "Ile kosztuje przelew BLIK w PKO Konto za Zero?"
            ),
            "a ile sam blik?": "Ile kosztuje przelew na telefon BLIK w PKO Konto za Zero?",
        }
    )
    _say(
        conversation,
        "ile kosztuje przelew blik w koncie za zero?",
        ragger,
        recorder,
        rewriter,
        "transfer",
    )
    assert conversation.product_id == "pko_konto_za_zero"
    _, trace = _say(conversation, "a ile sam blik?", ragger, recorder, rewriter, "transfer")

    assert ragger.calls[2][0] == "Ile kosztuje przelew na telefon BLIK w PKO Konto za Zero?"
    # Kontekst: poprzednia tura klienta i odpowiedź bota; produkt sesji przekazany modelowi.
    question, context, product_id = rewriter.calls[1]
    assert question == "a ile sam blik?" and product_id == "pko_konto_za_zero"
    assert ("user", "ile kosztuje przelew blik w koncie za zero?") in context
    assert trace["fallback"] is False and trace["rewrite"] == ragger.calls[2][0]
    assert trace["original"] == "a ile sam blik?" and trace["query"] == ragger.calls[2][0]
    assert trace["reasoning_effort"] == "minimal"  # widoczne w Debug obok modelu


@pytest.mark.parametrize(
    ("utterance", "topic", "rewrite", "hits", "needle"),
    [
        (
            "Ile kosztuje przelew natychmiastowy Express Elixir w serwisie internetowym?",
            "transfer",
            "Ile kosztuje przelew natychmiastowy Express Elixir w serwisie internetowym?",
            [SEPA, PROWADZENIE_ROR, EXPRESS, EXPRESS_04],
            "natychmiastowy",
        ),
        (
            "Jaka jest prowizja za przewalutowanie w dolarach?",
            "card",
            "Jaka jest opłata za przewalutowanie transakcji kartą w dolarach?",
            [PROWADZENIE_ROR, FX_ROR, FX_JUNIOR, FX_INTELIGO],
            None,  # stawka zależy od produktu → D-106: dopytanie, odpowiadacz nie widzi hitów
        ),
    ],
)
def test_toipa_fee_details_still_pick_the_evidence_row_with_a_rewritten_query(
    utterance: str, topic: str, rewrite: str, hits: list[Any], needle: str | None
) -> None:
    ragger, recorder = Ragger(hits), Recorder()
    rewriter = FakeRewriter({utterance.lower(): rewrite})
    _say(_conversation(), utterance, ragger, recorder, rewriter, topic)
    if needle is None:
        assert ragger.calls == []
        assert recorder.seen == []
    else:
        assert ragger.calls[0][0] == rewrite
        # prefer_detail_hits działa na treści fragmentów: wiersz z dowodem czynności pierwszy.
        assert needle in recorder.seen[0].text.lower()


# --- PII i fallback na poziomie tury -------------------------------------------------------------


def test_pii_in_the_client_question_never_reaches_the_model_or_the_ragger() -> None:
    seen: list[dict[str, Any]] = []
    rewriter = _rewriter("Ile kosztuje przelew?", seen)
    ragger, recorder = Ragger([PROWADZENIE_ROR]), Recorder()
    utterance = "ile kosztuje przelew, pesel 44051401359, telefon 600 700 800, mail jan@example.com"
    _say(_conversation("pko_konto_za_zero"), utterance, ragger, recorder, rewriter, "transfer")

    for secret in ("44051401359", "600 700 800", "jan@example.com"):
        assert secret not in json.dumps(seen, ensure_ascii=False)
        assert all(secret not in q for q, _ in ragger.calls)


def test_fallback_on_rewrite_failure_is_the_redacted_question_plus_product_name() -> None:
    ragger, recorder = Ragger([PROWADZENIE_ROR]), Recorder()
    rewriter = FakeRewriter({})  # model zwraca nieprawidłowy wynik
    _, trace = _say(
        _conversation("pko_konto_za_zero"),
        "ile kosztuje przelew, pesel 44051401359",
        ragger,
        recorder,
        rewriter,
        "transfer",
    )
    assert ragger.calls[0][0] == "PKO Konto za Zero ile kosztuje przelew, pesel [pesel]"
    assert trace["fallback"] is True and trace["fallback_reason"] == "invalid_output"
    assert trace["rewrite"] is None and trace["query"] == ragger.calls[0][0]


def test_rewrite_timeout_falls_back_without_blocking_the_turn() -> None:
    ragger, recorder = Ragger([PROWADZENIE_ROR]), Recorder()
    rewriter = FakeRewriter({"ile kosztuje przelew": "Ile kosztuje przelew?"}, delay=0.8)
    rewriter.timeout_s = 0.05
    _, trace = _say(
        _conversation("pko_konto_za_zero"),
        "ile kosztuje przelew",
        ragger,
        recorder,
        rewriter,
        "transfer",
    )
    assert trace["fallback"] is True and trace["fallback_reason"] == "timeout"
    assert ragger.calls[0][0] == "PKO Konto za Zero ile kosztuje przelew"
    assert isinstance(trace["latency_ms"], int)


def test_without_a_rewriter_the_trace_says_disabled() -> None:
    ragger, recorder = Ragger([PROWADZENIE_ROR]), Recorder()
    _, trace = _say(
        _conversation("pko_konto_za_zero"),
        "ile kosztuje przelew",
        ragger,
        recorder,
        None,
        "transfer",
    )
    assert trace["fallback"] is True and trace["fallback_reason"] == "disabled"
    assert trace["model"] is None and trace["reasoning_effort"] is None
    assert ragger.calls[0][0] == "PKO Konto za Zero ile kosztuje przelew"


def test_rewrite_cannot_restore_previous_account_after_an_explicit_switch() -> None:
    rewriter = _rewriter("Opłata za prowadzenie Konta za Zero")
    query, reason = rewriter.rewrite_checked(
        "A ile kosztuje prowadzenie Konta Aurum?",
        [("user", "Mam Konto za Zero")],
        products.PRODUCTS["konto_aurum"],
    )
    assert query is None and reason == "wrong_session_product"


def test_fallback_does_not_duplicate_a_product_the_customer_already_named_in_declension() -> None:
    """Na żywo „PKO Konto za Zero Ile … w Koncie za Zero?” gubiło wiersz taryfy."""
    ragger, recorder = Ragger([PROWADZENIE_ROR]), Recorder()
    _say(
        _conversation("pko_konto_za_zero"),
        "Ile kosztuje przelew zagraniczny w Koncie za Zero?",
        ragger,
        recorder,
        FakeRewriter({}),
        "transfer",
    )
    assert ragger.calls[0][0] == "Ile kosztuje przelew zagraniczny w Koncie za Zero?"


def test_fallback_keeps_adding_the_session_product_to_a_follow_up_without_it() -> None:
    ragger, recorder = Ragger([PROWADZENIE_ROR]), Recorder()
    _say(
        _conversation("pko_konto_za_zero"),
        "a ile kosztuje sam BLIK?",
        ragger,
        recorder,
        FakeRewriter({}),
        "transfer",
    )
    assert ragger.calls[0][0] == "PKO Konto za Zero a ile kosztuje sam BLIK?"


def test_provider_timeout_is_reported_as_timeout_not_provider_error() -> None:
    def slow(_request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow")

    client = OpenRouterClient("synthetic-key", transport=httpx.MockTransport(slow))
    assert QueryRewriter(client).rewrite_checked("ile kosztuje przelew", [], None) == (
        None,
        "timeout",
    )


# --- Rewrite równolegle z klasyfikacją (fix/sb-turn-latency) ------------------------------------


class SlowScripted(Scripted):
    def __init__(self, classification: Any, delay: float) -> None:
        super().__init__(classification)
        self.delay = delay

    def classify(self, text: str) -> Any:
        time.sleep(self.delay)
        return self.classification


def _timed_turn(
    text: str, rewriter: FakeRewriter, classify_delay: float, *, intent: str = "fees_question"
) -> tuple[float, Conversation, Ragger]:
    ragger, recorder = Ragger([PROWADZENIE_ROR]), Recorder()
    classification = classified(text, intent)
    classification = dataclasses.replace(
        classification, slots={**classification.slots, "fee_topic": "transfer"}
    )
    deps = TurnDeps(
        settings=Settings(_env_file=None, environment="test", classifier_backend="stub"),
        classifier=SlowScripted(classification, classify_delay),
        knowledge=ragger,
        escalation_store=EscalationStore(),
        answerer=recorder,  # type: ignore[arg-type]
        query_rewriter=rewriter,  # type: ignore[arg-type]
    )
    conversation = _conversation("pko_konto_za_zero")

    async def go() -> float:
        started = time.monotonic()
        [e async for e in run_turn(conversation, text, deps)]
        return time.monotonic() - started

    return asyncio.run(go()), conversation, ragger


def test_rewrite_runs_alongside_the_classifier_instead_of_after_it() -> None:
    """Klient czeka na dłuższy z dwóch etapów, nie na ich sumę; przepisane pytanie jest użyte."""
    rewriter = FakeRewriter({"ile kosztuje przelew": "Ile kosztuje przelew krajowy?"}, delay=0.6)
    elapsed, conversation, ragger = _timed_turn("ile kosztuje przelew", rewriter, 0.6)
    debug = conversation.turns[-1].debug_trace
    assert debug is not None
    trace = debug["query_rewrite"]
    assert trace["fallback"] is False and ragger.calls[0][0] == "Ile kosztuje przelew krajowy?"
    assert len(rewriter.calls) == 1  # jedno wywołanie modelu, bez dubla po klasyfikacji
    assert elapsed < 1.1  # sekwencyjnie: ≥ 1,2 s


def test_rewrite_that_outlasts_its_limit_still_falls_back_after_the_classifier() -> None:
    rewriter = FakeRewriter({"ile kosztuje przelew": "Ile kosztuje przelew krajowy?"}, delay=1.0)
    rewriter.timeout_s = 0.1  # limit liczony od startu rewrite, nie od końca klasyfikacji
    _, conversation, ragger = _timed_turn("ile kosztuje przelew", rewriter, 0.2)
    debug = conversation.turns[-1].debug_trace
    assert debug is not None
    trace = debug["query_rewrite"]
    assert trace["fallback"] is True and trace["fallback_reason"] == "timeout"
    assert ragger.calls[0][0] == "PKO Konto za Zero ile kosztuje przelew"


def test_rewrite_is_not_awaited_when_the_turn_does_not_need_knowledge() -> None:
    rewriter = FakeRewriter({}, delay=0.8)
    elapsed, _, ragger = _timed_turn("dzień dobry", rewriter, 0.0, intent="greeting")
    assert ragger.calls == [] and elapsed < 0.5


def test_default_rewrite_limit_covers_the_measured_model_latency() -> None:
    # Pomiar 2026-12-22: 1,7–2,4 s na pytanie; 1,5 s dawało timeout w każdej turze.
    assert Settings(_env_file=None).query_rewrite_timeout_s >= 2.5


# --- Model lite i rozumowanie tylko dla rewrite -------------------------------------------------


def test_default_rewrite_model_is_flash_lite_and_blank_env_keeps_it() -> None:
    assert Settings(_env_file=None).query_rewrite_model == "google/gemini-3.5-flash-lite"
    blank = Settings(_env_file=None, query_rewrite_model="  ")
    assert blank.query_rewrite_model == "google/gemini-3.5-flash-lite"
    custom = Settings(_env_file=None, query_rewrite_model="anthropic/claude-haiku-5-5")
    assert custom.query_rewrite_model == "anthropic/claude-haiku-5-5"


def test_price_caps_admit_flash_lite_list_price() -> None:
    # Cennik lite: 0,30 USD / mln wejścia, 2,50 USD / mln wyjścia (OpenRouter /models).
    from decimal import Decimal

    from bot_core.openrouter import price_caps

    input_cap, output_cap = price_caps(Settings(_env_file=None).openrouter_price_margin)
    assert input_cap >= Decimal("0.30") and output_cap >= Decimal("2.50")


def test_rewrite_sends_lowest_reasoning_while_default_call_keeps_minimal() -> None:
    seen: list[dict[str, Any]] = []
    rewriter = _rewriter("Ile kosztuje przelew BLIK?", seen)
    rewriter.rewrite_checked("blik", [], None)
    assert seen[0]["reasoning"] == {"effort": "minimal"}


def test_reasoning_field_can_be_omitted_per_call() -> None:
    seen: list[dict[str, Any]] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return httpx.Response(200, json=tool_response({"intents": []}))

    client = OpenRouterClient("synthetic-key", transport=httpx.MockTransport(handle))
    client.complete("hej", {"type": "object", "properties": {}}, "p", reasoning_effort=None)
    client.complete("hej", {"type": "object", "properties": {}}, "p")
    assert "reasoning" not in seen[0] and seen[1]["reasoning"] == {"effort": "minimal"}
