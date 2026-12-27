"""D-161: w głosie nie ma żadnego formatowania; prośba o formę = ta sama treść zwykłymi zdaniami.

Źródło: decyzja właściciela 2026-12-27 („w głosie nie może być formatowania”) i rozmowa P1
e348ce97… (voice: „pokaż w tabelce” → odmowa, potem „to nie w tabelce, po prostu przeczytaj”).
Dostawca i klasyfikator są syntetyczne — bez płatnych wywołań.
"""

import re
from typing import Any

from bot_core import gemini_live
from bot_core.answer import plain_markdown
from bot_core.knowledge import SearchResult
from bot_core.prompts import ANSWER_RULES_BY_CHANNEL, ANSWER_VOICE

from .test_chat_markdown import TABLE
from .test_format_requests import ABSTAIN, FEE_HIT, Chat

FORMATTING = re.compile(r"[|*#`]|^\s*(?:[-•]|\d+[.)])\s", re.MULTILINE)
CONTENT = "Konto Proste kosztuje 0 zł, a Konto Plus 2 zł miesięcznie."
RULES = {"koszty": "fees_question", "tabelce": "reformat_request", "pokaż": "unclear"}


def voice_chat(*replies: dict[str, Any]) -> Chat:
    return Chat(RULES, *replies, channel="voice")


def seed_content(chat: Chat) -> None:
    chat.conv.add_stored_turn("user", "ile kosztuje konto", intent="fees_question")
    chat.conv.add_stored_turn("bot", CONTENT, intent="fees_question")


def test_format_request_in_voice_reads_the_last_content_answer_in_plain_words() -> None:
    chat = voice_chat()
    seed_content(chat)
    chat.conv.add_stored_turn("user", "koszty przelewów", intent="fees_question")
    chat.conv.add_stored_turn("bot", ABSTAIN, intent="fees_question")

    said, _ = chat.turn("pokaż to w tabelce")

    assert said == [CONTENT]  # treść, nie odmowa; bez „powtarzam” i bez tłumaczenia o tabeli
    assert chat.requests == [] and chat.knowledge.queries == []


def test_asr_garbled_show_request_in_voice_is_not_an_abstain() -> None:
    """Rozmowa P1: ASR zwrócił „A weź to zabierz, a pokaż.” — klasyfikator: unclear."""
    chat = voice_chat()
    seed_content(chat)

    said, final = chat.turn("A weź to zabierz, a pokaż.")

    assert said == [CONTENT] and final.classification.intent == "reformat_request"
    assert "Nie zrozumiałem" not in " ".join(said) and ABSTAIN not in " ".join(said)


def test_voice_format_request_with_markdown_in_history_is_stripped_before_tts() -> None:
    chat = voice_chat()
    chat.conv.add_stored_turn("user", "ile kosztuje konto", intent="fees_question")
    chat.conv.add_stored_turn("bot", f"Zestawienie:\n{TABLE}", intent="fees_question")

    said, _ = chat.turn("pokaż to w tabelce")

    assert said and not FORMATTING.search(" ".join(said))
    assert "Konto Proste" in " ".join(said) and "10 zł" in " ".join(said)


def test_voice_model_markdown_is_stripped_in_the_code_guard() -> None:
    md = "## Opłaty\n- **Przelew BLIK**: `0 zł`\n> w serwisie internetowym"
    chat = Chat(
        {"opłaty": "fees_question"},
        {"sentences": [md], "sources": [0]},
        knowledge=SearchResult("ok", [FEE_HIT]),
        channel="voice",
    )
    said, _ = chat.turn("opłaty za przelew blik")
    assert "Przelew BLIK" in " ".join(said)  # odpowiedź doszła, nie odmowa
    assert not FORMATTING.search(" ".join(said)) and ">" not in " ".join(said)
    stored = chat.conv.turns[-1].text
    assert not FORMATTING.search(stored)  # zapis tury = to, co usłyszał klient


def test_plain_markdown_drops_headings_code_and_quotes() -> None:
    assert plain_markdown("# Opłaty\n`0 zł` > mało") == "Opłaty. 0 zł > mało."
    assert plain_markdown("> cytat") == "cytat."


def test_chat_keeps_its_tables() -> None:
    chat = Chat(RULES, channel="text")
    chat.conv.add_stored_turn("user", "ile kosztuje konto", intent="fees_question")
    chat.conv.add_stored_turn("bot", CONTENT, intent="fees_question")
    chat.turn("odmowa")
    assert "tabel" in ANSWER_RULES_BY_CHANNEL["text"].casefold()


def test_voice_prompts_forbid_formatting_and_the_table_excuse() -> None:
    rules = (
        ANSWER_RULES_BY_CHANNEL["voice"] + ANSWER_VOICE + gemini_live.SYSTEM_INSTRUCTION
    ).casefold()
    for word in ("tabel", "list", "markdown"):
        assert word in rules
    assert "zwykłymi zdaniami" in ANSWER_RULES_BY_CHANNEL["voice"]
    assert "nie możesz pokazać" in ANSWER_RULES_BY_CHANNEL["voice"]  # zakaz tłumaczenia
