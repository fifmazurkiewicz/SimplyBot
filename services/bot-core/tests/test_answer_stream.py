"""D-143: zdania odpowiedzi LLM wychodzą w trakcie generowania; odmowa i błędy zostają poprawne.

Oczekiwania z zadania właściciela: parser przyrostowy (granica kawałka, escapowane cudzysłowy,
polskie znaki), odmowa i dopytanie przy streamingu, zdanie z liczbą spoza dokumentów nie wychodzi.
Dostawca jest syntetyczny (SSE przez MockTransport), bez płatnych wywołań.
"""

import asyncio
import json
import time
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
from bot_core.answer import (
    _RETRACTION,
    KnowledgeAnswerer,
    SentenceParser,
)
from bot_core.config import Settings
from bot_core.conversations import Conversation
from bot_core.escalation import EscalationStore
from bot_core.knowledge import Hit, SearchResult
from bot_core.openrouter import OpenRouterClient
from bot_core.spans import Span, TurnRecord, current_turn, llm_timings
from bot_core.turns import TurnDeps, run_turn

from .test_knowledge_first_followups import Knowledge, classifier

HIT = Hit("fees", "Taryfa opłat", "Wypłata kosztuje 10 złotych.", "§ 4", 1)
NO_INFO = "Nie mam tej informacji"


def feed_all(text: str, size: int) -> list[str]:
    parser = SentenceParser()
    out: list[str] = []
    for i in range(0, len(text), size):
        out += parser.feed(text[i : i + size])
    return out


# --- parser przyrostowy ------------------------------------------------------------------


@pytest.mark.parametrize("size", [1, 2, 3, 7, 1000])
def test_sentence_cut_at_chunk_boundary_is_emitted_once_and_whole(size: int) -> None:
    doc = json.dumps(
        {"sentences": ["Pierwsze zdanie.", "Drugie zdanie."], "sources": [0]}, ensure_ascii=False
    )
    assert feed_all(doc, size) == ["Pierwsze zdanie.", "Drugie zdanie."]


@pytest.mark.parametrize("size", [1, 4, 1000])
def test_escaped_quotes_backslashes_and_unicode_escapes_are_decoded(size: int) -> None:
    sentences = ['Dokument „A” mówi: "zero" \\ ok.', "Zażółć gęślą jaźń – łódź."]
    for ensure_ascii in (True, False):  # \uXXXX albo surowe polskie znaki
        doc = json.dumps({"sentences": sentences, "sources": []}, ensure_ascii=ensure_ascii)
        assert feed_all(doc, size) == sentences


def test_sentence_is_not_emitted_before_its_closing_quote() -> None:
    parser = SentenceParser()
    assert parser.feed('{"sentences": ["Wypłata kosztuje dzie') == []
    assert parser.feed('sięć złotych."') == ["Wypłata kosztuje dziesięć złotych."]


def test_only_top_level_sentences_array_is_read() -> None:
    doc = (
        '{"reason": "[\\"nie\\"]", "sources": [1, 2], "sentences": ["Tak [1]."], '
        '"needs_clarification": false}'
    )
    assert feed_all(doc, 3) == ["Tak [1]."]
    # tablica o tej samej nazwie głębiej albo druga `sentences` nie dokłada zdań
    nested = '{"sentences": ["A."], "x": {"sentences": ["B."]}, "sentences": ["C."]}'
    assert feed_all(nested, 5) == ["A."]


def test_empty_sentences_array_emits_nothing() -> None:
    assert feed_all('{"sentences": [], "sources": [], "reason": "brak"}', 2) == []


# --- streaming przez klienta -------------------------------------------------------------


def sse_lines(arguments: dict[str, Any], *, split: int = 9) -> list[bytes]:
    text = json.dumps(arguments, ensure_ascii=False)
    parts = [text[i : i + split] for i in range(0, len(text), split)]
    chunks: list[dict[str, Any]] = [{"choices": [{"delta": {"content": p}}]} for p in parts]
    chunks.append({"choices": [{"delta": {}, "finish_reason": "stop"}]})
    chunks.append({"choices": [], "usage": {"cost": 0.001, "completion_tokens": 42}})
    lines = [f"data: {json.dumps(c, ensure_ascii=False)}\n\n".encode() for c in chunks]
    return [*lines, b"data: [DONE]\n\n"]


class Timeline(httpx.SyncByteStream):
    def __init__(self, lines: list[bytes], log: list[str]) -> None:
        self.lines, self.log = lines, log

    def __iter__(self) -> Iterator[bytes]:
        for i, line in enumerate(self.lines):
            self.log.append(f"chunk{i}")
            yield line
        self.log.append("stream-end")


def streaming_answerer(
    arguments: dict[str, Any], log: list[str], requests: list[dict[str, Any]] | None = None
) -> KnowledgeAnswerer:
    lines = sse_lines(arguments)

    def handle(request: httpx.Request) -> httpx.Response:
        if requests is not None:
            requests.append(json.loads(request.content))
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            stream=Timeline(lines, log),
        )

    return KnowledgeAnswerer(OpenRouterClient("synthetic", transport=httpx.MockTransport(handle)))


def ask(arguments: dict[str, Any], hit: Hit = HIT, **kw: Any) -> tuple[Any, list[str], list[str]]:
    log: list[str] = []
    heard: list[str] = []

    def on_sentence(sentence: str) -> None:
        heard.append(sentence)
        log.append(f"say:{sentence}")

    reply = streaming_answerer(arguments, log).answer(
        SearchResult("ok", [hit]), "ile kosztuje wypłata", on_sentence=on_sentence, **kw
    )
    return reply, heard, log


def test_first_sentence_is_spoken_before_the_model_has_finished() -> None:
    args = {
        "sentences": ["Wypłata kosztuje dziesięć złotych.", "Opłaty mogą się różnić."],
        "sources": [0],
    }
    reply, heard, log = ask(args)
    assert heard == args["sentences"] and reply.sentences == heard
    assert reply.citations == [HIT]
    # pierwsze zdanie wychodzi, zanim dojdzie sekcja `sources` (ostatnie kawałki strumienia)
    last_chunk = max(i for i, entry in enumerate(log) if entry.startswith("chunk"))
    assert log.index("say:Wypłata kosztuje dziesięć złotych.") < last_chunk


def test_timing_has_real_first_token_and_first_sentence() -> None:
    timings: dict[str, Any] = {}
    token = llm_timings.set(timings)
    try:
        ask({"sentences": ["Wypłata kosztuje dziesięć złotych."], "sources": [0]})
    finally:
        llm_timings.reset(token)
    timing = timings["answer_llm_ms"]
    assert timing["output_tokens"] == 42
    assert 0 <= timing["ttft_ms"] <= timing["first_sentence_ms"] <= timing["total_ms"]


# --- odmowa, dopytanie, błędy ------------------------------------------------------------


def test_model_decline_speaks_nothing_and_gives_the_standard_refusal() -> None:
    reply, heard, _ = ask({"sentences": [], "sources": [], "reason": "inny produkt"})
    assert heard == [] and NO_INFO in reply.sentences[0]
    assert reply.answer_trace["abstain_reason"] == "model_declined"


def test_refusal_worded_sentence_without_sources_is_never_spoken_early() -> None:
    reply, heard, _ = ask({"sentences": ["Nie mam informacji o tej opłacie."], "sources": []})
    assert heard == []
    assert NO_INFO in reply.sentences[0] and reply.citations == []


def test_ungrounded_amount_is_not_spoken_and_answer_is_rejected() -> None:
    reply, heard, _ = ask({"sentences": ["Wypłata kosztuje 99 złotych."], "sources": [0]})
    assert heard == []
    assert NO_INFO in reply.sentences[0] and reply.citations == []
    assert reply.answer_trace["detail"] == "ungrounded_number"


def test_later_ungrounded_sentence_keeps_order_and_is_corrected_after_the_spoken_one() -> None:
    args = {
        "sentences": ["Wypłata kosztuje dziesięć złotych.", "Za granicą płacisz 77 złotych."],
        "sources": [0],
    }
    reply, heard, _ = ask(args)
    assert heard == ["Wypłata kosztuje dziesięć złotych."]
    assert reply.sentences == [*heard, _RETRACTION]
    assert reply.citations == []
    assert reply.answer_trace["streamed_before_reject"] == 1


def test_invalid_sources_after_spoken_sentence_are_corrected_not_hidden() -> None:
    reply, heard, _ = ask({"sentences": ["Wypłata kosztuje dziesięć złotych."], "sources": [5]})
    assert heard == ["Wypłata kosztuje dziesięć złotych."]
    assert reply.sentences == [*heard, _RETRACTION] and reply.citations == []


def test_clarifying_question_is_streamed_and_marked() -> None:
    args = {
        "sentences": ["O które konto chodzi?"],
        "sources": [],
        "needs_clarification": True,
        "reason": "kilka kont",
    }
    reply, heard, _ = ask(args)
    assert heard == ["O które konto chodzi?"] == reply.sentences
    assert reply.knowledge_answer["needs_clarification"] is True and reply.citations == []


def test_provider_failure_after_first_sentence_keeps_what_the_client_heard() -> None:
    args = {"sentences": ["Wypłata kosztuje dziesięć złotych."], "sources": [0]}
    lines = sse_lines(args)[:8]  # strumień urywa się bez [DONE]
    log: list[str] = []
    model = KnowledgeAnswerer(
        OpenRouterClient(
            "synthetic",
            transport=httpx.MockTransport(
                lambda request: httpx.Response(
                    200, headers={"content-type": "text/event-stream"}, stream=Timeline(lines, log)
                )
            ),
        )
    )
    heard: list[str] = []
    reply = model.answer(SearchResult("ok", [HIT]), "wypłata", on_sentence=heard.append)
    assert heard == ["Wypłata kosztuje dziesięć złotych."]
    assert reply.sentences[: len(heard)] == heard and len(reply.sentences) > len(heard)
    assert reply.citations == []


def test_pii_is_masked_in_streamed_sentences() -> None:
    reply, heard, _ = ask(
        {"sentences": ["Wypłata kosztuje 10 złotych, PESEL 44051401359."], "sources": [0]}
    )
    assert heard and "44051401359" not in heard[0] and heard == reply.sentences[: len(heard)]


# --- cała tura: czat i głos --------------------------------------------------------------


def turn_deps(arguments: dict[str, Any], log: list[str]) -> TurnDeps:
    return TurnDeps(
        settings=Settings(_env_file=None, environment="test", classifier_backend="stub"),
        classifier=classifier(),
        knowledge=Knowledge(),
        escalation_store=EscalationStore(),
        answerer=streaming_answerer(arguments, log),
    )


def run(
    channel: str, arguments: dict[str, Any]
) -> tuple[list[tuple[str, str | None]], Conversation]:
    conv = Conversation("c1", channel, "persona", None, owner_account_id="owner")  # type: ignore[arg-type]
    log: list[str] = []

    async def go() -> list[tuple[str, str | None]]:
        deps = turn_deps(arguments, log)
        return [(e.kind, e.text) async for e in run_turn(conv, "Ile kosztuje wypłata?", deps)]

    return asyncio.run(go()), conv


@pytest.mark.parametrize("channel", ["text", "voice"])
def test_turn_delivers_each_sentence_once_in_order_and_records_the_same_text(channel: str) -> None:
    args = {
        "sentences": ["Wypłaty są bezpłatne.", "Opłaty mogą się różnić."],
        "sources": [0],
    }
    events, conv = run(channel, args)
    sentences = [text for kind, text in events if kind == "sentence"]
    assert sentences == args["sentences"]
    assert events[-1][0] == "final"
    assert conv.turns[-1].text == " ".join(args["sentences"])


def test_turn_refusal_is_the_standard_answer_without_early_speech() -> None:
    events, conv = run("voice", {"sentences": [], "sources": [], "reason": "brak"})
    sentences = [text for kind, text in events if kind == "sentence"]
    assert NO_INFO in (sentences[0] or "")
    assert conv.turns[-1].text == " ".join(s or "" for s in sentences)


def test_voice_turn_reads_a_short_title_not_the_full_document_name() -> None:
    title = "02-dzial-i-pko-konto-za-zero"
    events, _ = run("voice", {"sentences": [f"Wypłaty są bezpłatne, {title}."], "sources": [0]})
    spoken = " ".join(text or "" for kind, text in events if kind == "sentence")
    assert title not in spoken


def test_turn_after_streamed_then_rejected_answer_records_what_was_heard() -> None:
    args = {"sentences": ["Wypłaty są bezpłatne.", "Za granicą 55 złotych."], "sources": [0]}
    events, conv = run("text", args)
    sentences = [text for kind, text in events if kind == "sentence"]
    assert sentences == ["Wypłaty są bezpłatne.", _RETRACTION]
    assert conv.turns[-1].text == " ".join(s or "" for s in sentences)


def test_llm_request_marks_when_the_answer_request_left_within_the_turn(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """D-160: `llm_request_ms + ttft_ms` to pierwszy token liczony od początku tury."""
    now = [100.0]
    monkeypatch.setattr(time, "perf_counter", lambda: now[0])

    class SlowKnowledge(Knowledge):
        async def search(self, query: str, **kwargs: Any) -> SearchResult:
            now[0] += 2.0  # praca przed wywołaniem modelu odpowiedzi
            return await super().search(query, **kwargs)

    class TimedStream(httpx.SyncByteStream):
        def __iter__(self) -> Iterator[bytes]:
            first, *rest = sse_lines({"sentences": ["Wypłaty są bezpłatne."], "sources": [0]})
            now[0] += 0.5
            yield first
            now[0] += 1.0
            yield from rest

    transport = httpx.MockTransport(
        lambda _r: httpx.Response(
            200, headers={"content-type": "text/event-stream"}, stream=TimedStream()
        )
    )
    deps = TurnDeps(
        settings=Settings(_env_file=None, environment="test"),
        classifier=classifier(),
        knowledge=SlowKnowledge(),
        escalation_store=EscalationStore(),
        answerer=KnowledgeAnswerer(OpenRouterClient("synthetic", transport=transport)),
    )
    conv = Conversation("c-mark", "text", "pers", None, owner_account_id="t")
    record = TurnRecord(conv, "x", "trace", "req", Span("turn"))

    async def go() -> None:
        current_turn.set(record)  # spany tury jak przy włączonym Langfuse
        async for _ in run_turn(conv, "Ile kosztuje wypłata?", deps):
            pass

    with caplog.at_level("INFO", logger="bot_core.turns"):
        asyncio.run(go())

    (logged,) = [r for r in caplog.records if r.getMessage() == "turn latency"]
    assert logged.__dict__["latency_ms"]["answer_ttft_ms"] == 2500
    trace = conv.turns[-1].debug_trace
    assert trace is not None
    timing = trace["timing"]["llm"]["answer_llm_ms"]
    assert (timing["llm_request_ms"], timing["ttft_ms"], timing["total_ms"]) == (2000, 500, 1500)
    (span,) = [s for s in record.spans if s.name == "answer_llm" and s.kind == "generation"]
    assert span.metadata["llm_request_ms"] == 2000
    # D-162: płaska metryka obok etapów i w logu tury; bez przepisania jest null.
    stages = trace["timing"]["stages"]
    assert (stages["answer_ttft_ms"], stages["rewrite_ttft_ms"]) == (2500, None)


def test_answer_timeout_leaves_ttft_metric_null() -> None:
    """D-162: błąd wywołania modelu odpowiedzi → null, tura kończy się jak dotąd."""

    def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("synthetic", request=request)

    client = OpenRouterClient("synthetic", transport=httpx.MockTransport(timeout))
    deps = TurnDeps(
        settings=Settings(_env_file=None, environment="test"),
        classifier=classifier(),
        knowledge=Knowledge(),
        escalation_store=EscalationStore(),
        answerer=KnowledgeAnswerer(client),
    )
    conv = Conversation("c-null", "text", "pers", None, owner_account_id="t")

    async def go() -> None:
        async for _ in run_turn(conv, "Ile kosztuje wypłata?", deps):
            pass

    asyncio.run(go())

    trace = conv.turns[-1].debug_trace
    assert trace is not None
    assert trace["timing"]["stages"]["answer_ttft_ms"] is None


# --- D-165: przyrosty zdania w czacie ----------------------------------------------------


def drafts(arguments: dict[str, Any]) -> tuple[Any, list[tuple[str, str | None]]]:
    """Zdarzenia w kolejności, w jakiej widzi je klient: delta / retract / sentence."""
    seen: list[tuple[str, str | None]] = []
    reply = streaming_answerer(arguments, []).answer(
        SearchResult("ok", [HIT]),
        "ile kosztuje wypłata",
        on_sentence=lambda s: seen.append(("sentence", s)),
        on_draft=lambda p: seen.append(("retract", None) if p is None else ("delta", p)),
    )
    return reply, seen


def screen(seen: list[tuple[str, str | None]]) -> list[str]:
    """Wszystkie stany ekranu, jakie zobaczył użytkownik."""
    done: list[str] = []
    draft, states = "", []
    for kind, text in seen:
        draft = draft + (text or "") if kind == "delta" else ""
        if kind == "sentence":
            done.append(text or "")
        states.append(" ".join([*done, draft]).strip())
    return states


@pytest.mark.parametrize(
    "partial",
    ['{"sentences": ["Zero \\', '{"sentences": ["Zero \\u01', '{"sentences": ["Zero \\ud83d'],
)
def test_partial_sentence_never_contains_half_an_escape(partial: str) -> None:
    parser = SentenceParser()
    parser.feed(partial)
    assert parser.partial() == "Zero "


def test_sentence_arrives_word_by_word_before_it_is_complete() -> None:
    sentences = ["Wypłata z bankomatu kosztuje dziesięć złotych.", "Opłaty mogą się różnić."]
    _, seen = drafts({"sentences": sentences, "sources": [0]})
    assert [t for k, t in seen if k == "sentence"] == sentences
    first = seen.index(("sentence", sentences[0]))
    pieces = [t or "" for k, t in seen[:first] if k == "delta"]
    assert len(pieces) > 1 and sentences[0].startswith("".join(pieces))
    assert ("retract", None) not in seen


def test_ungrounded_amount_is_never_on_screen_and_the_draft_is_retracted() -> None:
    reply, seen = drafts(
        {"sentences": ["Za wypłatę z bankomatu zapłacisz 99 złotych."], "sources": [0]}
    )
    assert any(k == "delta" for k, _ in seen)  # początek zdania był widoczny
    assert seen[-1] == ("retract", None)
    assert not any("99" in state for state in screen(seen))
    assert reply.answer_trace["detail"] == "ungrounded_number"


def test_refusal_worded_first_sentence_is_retracted() -> None:
    _, seen = drafts({"sentences": ["Niestety nie mam informacji o tej opłacie."], "sources": []})
    assert not any("informacji" in state for state in screen(seen))
    assert screen(seen)[-1] == ""


@pytest.mark.parametrize("secret", ["44051401359", "4111 1111 1111 1111"])
def test_secret_numbers_never_appear_in_drafts(secret: str) -> None:
    _, seen = drafts(
        {"sentences": [f"Twój numer to {secret} i tyle wiem o wypłacie."], "sources": [0]}
    )
    assert not any(secret[:4] in state for state in screen(seen))


def test_stream_cut_mid_sentence_retracts_the_draft_before_final() -> None:
    lines = sse_lines({"sentences": ["Wypłata z bankomatu kosztuje dziesięć złotych."]})[:4]
    deps = turn_deps({}, [])
    deps = TurnDeps(
        settings=deps.settings,
        classifier=deps.classifier,
        knowledge=deps.knowledge,
        escalation_store=deps.escalation_store,
        answerer=KnowledgeAnswerer(
            OpenRouterClient(
                "synthetic",
                transport=httpx.MockTransport(
                    lambda _r: httpx.Response(
                        200,
                        headers={"content-type": "text/event-stream"},
                        stream=Timeline(lines, []),
                    )
                ),
            )
        ),
    )
    conv = Conversation("c-cut", "text", "persona", None, owner_account_id="owner")

    async def go() -> list[str]:
        return [e.kind async for e in run_turn(conv, "Ile kosztuje wypłata?", deps)]

    kinds = asyncio.run(go())
    assert "delta" in kinds and kinds[-1] == "final"
    assert kinds.index("delta") < kinds.index("retract") < kinds.index("sentence")
    assert "bankomatu" not in conv.turns[-1].text


@pytest.mark.parametrize(("channel", "streams"), [("text", True), ("voice", False)])
def test_only_the_text_channel_gets_deltas(channel: str, streams: bool) -> None:
    args = {"sentences": ["Wypłaty z bankomatów są bezpłatne."], "sources": [0]}
    events, conv = run(channel, args)
    assert any(kind == "delta" for kind, _ in events) is streams
    assert [t for k, t in events if k == "sentence"] == args["sentences"]
    assert conv.turns[-1].text == args["sentences"][0]


# --- uszkodzone polskie znaki (rozmowa 74ef5ded…) ----------------------------------------


@pytest.mark.parametrize("size", [1, 2, 3, 5, 64])
def test_network_chunks_cutting_multibyte_characters_do_not_damage_text(size: int) -> None:
    sentences = ["Koszt zależy od rodzaju przelewu.", "Sprawdź szczegóły „Konta” – gęślą jaźń."]
    body = b"".join(sse_lines({"sentences": sentences, "sources": [0]}))

    class Sliced(httpx.SyncByteStream):
        def __iter__(self) -> Iterator[bytes]:
            for i in range(0, len(body), size):
                yield body[i : i + size]

    transport = httpx.MockTransport(
        lambda _: httpx.Response(
            200, headers={"content-type": "text/event-stream"}, stream=Sliced()
        )
    )
    heard: list[str] = []
    reply = KnowledgeAnswerer(OpenRouterClient("synthetic", transport=transport)).answer(
        SearchResult("ok", [HIT]), "ile kosztuje wypłata", on_sentence=heard.append
    )
    assert reply.sentences == heard == sentences


def test_percent_encoded_polish_letters_from_the_model_are_repaired_everywhere() -> None:
    broken = "Czy chcesz sprawdzić szczeg%C3%B3%C5%82y dla konkretnego konta?"
    fixed = "Czy chcesz sprawdzić szczegóły dla konkretnego konta?"
    reply, seen = drafts({"sentences": [broken], "sources": [0]})
    assert reply.sentences == [fixed]
    assert seen[-1] == ("sentence", fixed)
    assert any(k == "delta" and "szczegół" in (t or "") for k, t in seen)
    assert not any("%" in state for state in screen(seen))
    assert ("retract", None) not in seen
    # surowy tekst modelu zostaje w śladzie Debug
    assert reply.answer_trace["model"]["sentences"] == [broken]


def test_percent_encoding_is_repaired_in_the_offered_question() -> None:
    reply, _, _ = ask(
        {
            "sentences": ["Wypłata kosztuje dziesięć złotych."],
            "sources": [0],
            "offer": "Jakie są szczeg%c3%b3ły opłat?",
        }
    )
    assert reply.knowledge_answer["offer"] == "Jakie są szczegóły opłat?"


@pytest.mark.parametrize(
    "sentence",
    [
        "Formularz: https://bank.example/op%C5%82aty oraz www.bank.example?q=%C5%82",
        "Zobacz [opłaty](/dokumenty/op%C5%82aty).",
        "Spacja to %20, a ciąg %C3%28 nie jest literą.",
        "Znak sterujący %E2%80%AE zostaje zapisany jak był.",
    ],
)
def test_links_and_other_percent_sequences_stay_untouched(sentence: str) -> None:
    # dokument zawiera to samo, żeby strażnik liczb i linków nie odrzucił zdania
    hit = Hit(
        "fees",
        "Taryfa opłat",
        sentence,
        "§ 4",
        1,
        url="https://bank.example/op%C5%82aty",
    )
    reply, _, _ = ask({"sentences": [sentence], "sources": [0]}, hit)
    assert reply.sentences == [sentence]
