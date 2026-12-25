"""D-152: telefon i e-mail banku z dokumentów nie są maskowane; sekrety klienta nadal tak."""

import json
from typing import Any

import pytest
from bot_core.answer import speak_sentence
from bot_core.knowledge import Hit, SearchResult
from bot_core.persona.masking import redact_pii

from .test_bot_core_answer import answerer

INFOLINIA = Hit(
    "k",
    "Kontakt z bankiem",
    "Infolinia: 800 302 302 (bezpłatnie), mail: pomoc@bank.example. PESEL wzoru: 44051401359.",
    "§ 2",
    1,
)


def sent_payload(requests: list[dict[str, Any]]) -> dict[str, Any]:
    payload: dict[str, Any] = json.loads(requests[0]["messages"][-1]["content"])
    return payload


@pytest.mark.parametrize("channel", ["text", "voice"])
def test_llm_gets_bank_phone_and_email_unmasked(channel: Any) -> None:
    requests: list[dict[str, Any]] = []
    model = answerer({"sentences": ["Infolinia: 800 302 302."], "sources": [0]}, requests)
    model.answer(SearchResult("ok", [INFOLINIA]), "numer infolinii?", channel=channel)
    text = sent_payload(requests)["documents"][0]["text"]
    assert "800 302 302" in text and "pomoc@bank.example" in text
    assert "[telefon]" not in text and "[email]" not in text
    assert "44051401359" not in text  # PESEL nadal maskowany


def test_customer_phone_in_question_still_masked() -> None:
    requests: list[dict[str, Any]] = []
    model = answerer({"sentences": ["Infolinia: 800 302 302."], "sources": [0]}, requests)
    model.answer(
        SearchResult("ok", [INFOLINIA]), "mój numer 600 700 800, a infolinia?", channel="text"
    )
    question = sent_payload(requests)["question"]
    assert "600 700 800" not in question


@pytest.mark.parametrize("channel", ["text", "voice"])
def test_customer_gets_document_number_and_email(channel: Any) -> None:
    model = answerer(
        {
            "sentences": ["Infolinia: 800 302 302.", "Napisz na pomoc@bank.example."],
            "sources": [0],
        },
        [],
    )
    reply = model.answer(SearchResult("ok", [INFOLINIA]), "kontakt?", channel=channel)
    text = " ".join(reply.sentences)
    assert "800 302 302" in text and "pomoc@bank.example" in text
    assert reply.answer_trace is not None
    assert reply.answer_trace["detail"] is None  # post-check D-151 się nie odpala
    assert "stronie banku" not in text


def test_number_not_in_documents_still_rejected() -> None:
    model = answerer({"sentences": ["Infolinia: 801 111 222."], "sources": [0]}, [])
    reply = model.answer(SearchResult("ok", [INFOLINIA]), "numer?", channel="text")
    assert reply.answer_trace is not None
    assert reply.answer_trace["detail"] == "ungrounded_number"


def test_postcheck_still_replaces_real_placeholder() -> None:
    model = answerer({"sentences": ["Zadzwoń na [telefon]."], "sources": [0]}, [])
    reply = model.answer(SearchResult("ok", [INFOLINIA]), "numer?", channel="text")
    assert "[telefon]" not in " ".join(reply.sentences)


@pytest.mark.parametrize(
    ("text", "secret"),
    [
        ("PIN to 9911", "9911"),
        ("pesel 44051401359", "44051401359"),
        ("karta 4111 1111 1111 1111", "4111 1111 1111"),
        ("rachunek PL61 1090 1014 0000 0712 1981 2874", "0712 1981"),
    ],
)
def test_secrets_masked_even_when_contacts_kept(text: str, secret: str) -> None:
    assert secret not in redact_pii(text, keep_contacts=True)


def test_default_redaction_still_masks_contacts() -> None:
    out = redact_pii("tel 600 700 800, jan@example.com")
    assert "600 700 800" not in out and "jan@example.com" not in out


@pytest.mark.parametrize(
    ("written", "spoken"),
    [
        (
            "Zadzwoń 800 302 302.",
            "Zadzwoń osiem zero zero, trzy zero dwa, trzy zero dwa.",
        ),
        (
            "Numer +48 22 123 45 67.",
            "Numer plus cztery osiem, dwa dwa, jeden dwa trzy, cztery pięć, sześć siedem.",
        ),
        ("Opłata 100 000 000 zł.", "Opłata sto milionów złotych."),
        ("Okres 30 dni.", "Okres trzydzieści dni."),
    ],
)
def test_voice_reads_phone_digit_by_digit(written: str, spoken: str) -> None:
    assert speak_sentence(written, []) == spoken
