"""D-151: cyfry → słowa przed TTS, znaczniki anonimizacji nigdy do klienta, strażnik liczb."""

from typing import Any

import pytest
from bot_core.answer import speak_sentence
from bot_core.knowledge import Hit, SearchResult
from bot_core.responder import Reply

from .test_bot_core_answer import answerer

RATE = Hit("rates", "Konto Dziecka", "Oprocentowanie wynosi 0,30% w skali roku.", "§ 1", 1)
CONTACT = Hit("c", "Kontakt", "Zadzwoń na numer [telefon] lub napisz na [email].", "§ 2", 1)


@pytest.mark.parametrize(
    ("written", "spoken"),
    [
        ("Oprocentowanie 0,30%.", "Oprocentowanie zero przecinek trzydzieści procent."),
        ("Opłata 12,50 zł.", "Opłata dwanaście złotych pięćdziesiąt groszy."),
        ("Opłata 10 zł.", "Opłata dziesięć złotych."),
        ("Okres 30 dni.", "Okres trzydzieści dni."),
        ("Od 2026-12-25 o 10:30.", "Od 2026-12-25 o 10:30."),
    ],
)
def test_voice_reads_digits_as_polish_words(written: str, spoken: str) -> None:
    assert speak_sentence(written, []) == spoken


def test_voice_reply_keeps_digits_for_guard_then_speaks_words() -> None:
    model = answerer({"sentences": ["Oprocentowanie to 0,30%."], "sources": [0]}, [])
    reply = model.answer(SearchResult("ok", [RATE]), "oprocentowanie?", channel="voice")
    assert reply.sentences == ["Oprocentowanie to 0,30%."]  # guard przeszedł na cyfrach
    assert speak_sentence(reply.sentences[0], []) == (
        "Oprocentowanie to zero przecinek trzydzieści procent."
    )


def test_number_outside_documents_is_still_rejected() -> None:
    model = answerer({"sentences": ["Oprocentowanie to 0,50%."], "sources": [0]}, [])
    reply = model.answer(SearchResult("ok", [RATE]), "oprocentowanie?", channel="voice")
    assert trace(reply)["detail"] == "ungrounded_number"
    assert "0,50" not in " ".join(reply.sentences)


@pytest.mark.parametrize("channel", ["text", "voice"])
def test_masked_placeholder_never_reaches_customer(channel: Any) -> None:
    model = answerer(
        {"sentences": ["Zadzwoń na numer [telefon].", "Pomożemy."], "sources": [0]}, []
    )
    reply = model.answer(SearchResult("ok", [CONTACT]), "numer infolinii?", channel=channel)
    text = " ".join(reply.sentences)
    assert "[" not in text
    assert "numeru telefonu" in text
    assert "stronie banku lub w aplikacji" in text
    assert "anonimiz" not in text.casefold()
    assert trace(reply)["detail"] == "masked_placeholder"
    assert "Zadzwoń na numer [telefon]." in trace(reply)["rejected_sentences"]


def test_markdown_link_is_not_a_placeholder() -> None:
    model = answerer({"sentences": ["Zob. [Kontakt](https://bank.example/k)."], "sources": [0]}, [])
    reply = model.answer(SearchResult("ok", [CONTACT]), "kontakt?")
    assert reply.sentences == ["Zob. [Kontakt](https://bank.example/k)."]
    assert trace(reply)["detail"] is None


def trace(reply: Reply) -> dict[str, Any]:
    assert reply.answer_trace is not None
    return reply.answer_trace
