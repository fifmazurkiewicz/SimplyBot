"""D-154: Markdown w czacie (tabela, lista, pogrubienie), przeformatowanie ostatniej odpowiedzi,
zestawienie „dla każdego konta”; głos nigdy nie dostaje Markdown.

Dostawca i klasyfikator są syntetyczne (MockTransport), bez płatnych wywołań.
"""

import asyncio
import json
from typing import Any

import httpx
import pytest
from bot_core.answer import KnowledgeAnswerer, speak_sentence
from bot_core.config import Settings
from bot_core.conversations import Conversation
from bot_core.escalation import EscalationStore
from bot_core.knowledge import Hit, SearchResult
from bot_core.openrouter import OpenRouterClient
from bot_core.turns import TurnDeps, run_turn

from .decisions_fake import fake_classifier
from .test_answer_stream import sse_lines

TITLE = "Taryfa opłat — wypłaty"
DOC = (
    "Wypłata z bankomatu banku: Konto Proste 0 zł, Konto Plus 2 zł. "
    "Wypłata za granicą: Konto Proste 10 zł, Konto Plus 8 zł."
)
HIT = Hit("tar", TITLE, DOC, "s. 1", 1.0, url="https://bank.example/taryfa.pdf")
TABLE = (
    "| Produkt | Bankomaty banku | Za granicą |\n|---|---|---|\n"
    "| **Konto Proste** | 0 zł | 10 zł |\n| **Konto Plus** | 2 zł | 8 zł |"
)


def answerer(*replies: dict[str, Any]) -> tuple[KnowledgeAnswerer, list[dict[str, Any]]]:
    requests: list[dict[str, Any]] = []

    def handle(request: httpx.Request) -> httpx.Response:
        requests.append(json.loads(request.content))
        body = replies[min(len(requests), len(replies)) - 1]
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            content=b"".join(sse_lines(body, split=40)),
        )

    client = OpenRouterClient("synthetic", transport=httpx.MockTransport(handle))
    return KnowledgeAnswerer(client), requests


def ask(arguments: dict[str, Any]) -> Any:
    heard: list[str] = []
    ans, _ = answerer(arguments)
    reply = ans.answer(SearchResult("ok", [HIT]), "opłaty", on_sentence=heard.append)
    return reply, heard


# --- Markdown w odpowiedzi czatu ---------------------------------------------------------


def test_table_block_is_streamed_whole_and_kept_as_markdown() -> None:
    args = {"sentences": ["Oto zestawienie:", TABLE], "sources": [0]}
    reply, heard = ask(args)
    assert heard == ["Oto zestawienie:", TABLE]
    assert reply.sentences == heard and reply.citations == [HIT]


def test_table_with_a_number_outside_the_documents_is_rejected() -> None:
    bad = TABLE.replace("8 zł", "77 zł")
    reply, heard = ask({"sentences": ["Oto zestawienie:", bad], "sources": [0]})
    assert heard == ["Oto zestawienie:"]  # tabela z obcą liczbą nie wychodzi do klienta
    assert reply.answer_trace["detail"] == "ungrounded_number"
    assert reply.citations == [] and all("77" not in s for s in reply.sentences)


def test_numbered_list_markers_are_not_treated_as_amounts() -> None:
    steps = "1. Wejdź w bankomat.\n2. Wybierz wypłatę 10 zł."
    reply, heard = ask({"sentences": [steps], "sources": [0]})
    assert heard == [steps] and reply.answer_trace["abstain_reason"] is None


# --- głos nie dostaje Markdown -----------------------------------------------------------


def test_voice_turns_a_table_into_plain_sentences_per_product() -> None:
    spoken = speak_sentence(TABLE, [TITLE])
    assert not any(ch in spoken for ch in "|*#")
    assert "Konto Proste: Bankomaty banku zero złotych, Za granicą dziesięć złotych." in spoken
    assert "Konto Plus: Bankomaty banku dwa złote, Za granicą osiem złotych." in spoken


def test_voice_strips_bold_and_list_markers() -> None:
    spoken = speak_sentence("- **Konto Proste** kosztuje 0 zł\n- Konto Plus 2 zł", [])
    assert "*" not in spoken and "- " not in spoken
    assert spoken.startswith("Konto Proste kosztuje zero złotych.")


# --- przeformatowanie i zestawienie w turze ----------------------------------------------


class Knowledge:
    def __init__(self) -> None:
        self.queries: list[str] = []

    async def search(self, query: str, **kwargs: Any) -> SearchResult:
        self.queries.append(query)
        return SearchResult("ok", [HIT])


class Chat:
    def __init__(self, *replies: dict[str, Any], intent: str = "reformat_request") -> None:
        self.knowledge = Knowledge()
        ans, self.requests = answerer(*replies)

        def rule(current: str, history: str) -> tuple[str, float]:
            if "tabelk" in current or "wypunktuj" in current:
                return intent, 0.95
            return "fees_question", 0.95

        self.conv = Conversation("c1", "text", "persona", None, owner_account_id="owner")
        self.deps = TurnDeps(
            settings=Settings(_env_file=None, environment="test", classifier_backend="stub"),
            classifier=fake_classifier(rule),
            knowledge=self.knowledge,
            escalation_store=EscalationStore(),
            answerer=ans,
        )

    def turn(self, text: str) -> tuple[list[str], Any]:
        async def run() -> list[Any]:
            return [e async for e in run_turn(self.conv, text, self.deps)]

        events = asyncio.run(run())
        return [e.text for e in events if e.kind == "sentence"], events[-1]


PROSE = {
    "sentences": [
        "Wypłata w bankomatach banku to 0 zł dla Konta Proste i 2 zł dla Konta Plus, "
        "a za granicą 10 zł i 8 zł."
    ],
    "sources": [0],
}


def test_show_table_reformats_last_answer_without_a_new_search() -> None:
    chat = Chat(PROSE, {"sentences": ["Zestawienie:", TABLE], "sources": [0]})
    first, _ = chat.turn("Ile kosztuje wypłata z bankomatu dla Konta Proste?")
    said, final = chat.turn("a pokaż tabelkę")

    assert said == ["Zestawienie:", TABLE]
    assert len(chat.knowledge.queries) == 1  # tylko pierwsze pytanie szukało
    assert [c.title for c in final.citations] == [TITLE]  # te same dokumenty co poprzednio
    # jedynym „dokumentem” dla modelu jest poprzednia odpowiedź
    docs = json.loads(chat.requests[1]["messages"][-1]["content"])["documents"]
    assert len(docs) == 1 and docs[0]["text"] == first[0]


def test_reformat_that_adds_a_new_number_falls_back_to_repeating_the_answer() -> None:
    wrong = TABLE.replace("8 zł", "99 zł")
    chat = Chat(PROSE, {"sentences": [wrong], "sources": [0]})
    first, _ = chat.turn("Ile kosztuje wypłata z bankomatu dla Konta Proste?")
    said, _ = chat.turn("a pokaż tabelkę")
    assert "99" not in " ".join(said)
    assert said[-1] == first[0]


def test_reformat_without_a_previous_answer_does_not_search_or_invent() -> None:
    chat = Chat({"sentences": [TABLE], "sources": [0]})
    said, _ = chat.turn("pokaż tabelkę")
    assert chat.knowledge.queries == [] and chat.requests == []
    assert said == ["Co mam powtórzyć?"]


@pytest.mark.parametrize(
    "ask_text", ["pokaż tabelę z opłatami dla każdego konta", "Porównaj opłaty kart"]
)
def test_request_for_a_summary_of_all_products_searches_instead_of_asking_which(
    ask_text: str,
) -> None:
    chat = Chat({"sentences": ["Oto zestawienie:", TABLE], "sources": [0]})
    said, final = chat.turn(ask_text)
    assert len(chat.knowledge.queries) == 1
    assert TABLE in said and not (final.knowledge_answer or {}).get("needs_clarification")


def test_a_fee_question_without_a_summary_request_still_asks_for_the_product() -> None:
    chat = Chat({"sentences": [TABLE], "sources": [0]})
    said, _ = chat.turn("ile wynoszą opłaty")
    # D-164: temat nieustalony → wyszukiwanie i odpowiedź modelu, nie lokalne „doprecyzuj”.
    assert chat.knowledge.queries
    assert not any("Doprecyzuj" in sentence for sentence in said)
