"""D-159: prośby o formę (tabela/lista) w czacie — regresje z rozmowy P1 (kroki 4–6).

Oczekiwane zachowanie wynika z zgłoszenia: format + nowe pytanie = zwykła intencja merytoryczna
z instrukcją formy dla generatora; czysty reformat sięga po ostatnią odpowiedź Z TREŚCIĄ
(nie po odmowę); katalog produktów może być tabelą (tylko czat). Dostawca, klasyfikator
i Ragger są syntetyczne — bez płatnych wywołań.
"""

import asyncio
import json
from typing import Any

from bot_core.config import Settings
from bot_core.conversations import Conversation
from bot_core.escalation import EscalationStore
from bot_core.knowledge import Hit, SearchResult
from bot_core.turns import TurnDeps, run_turn

from .decisions_fake import fake_classifier
from .test_chat_markdown import TABLE, TITLE, answerer

FEE_HIT = Hit(
    "blik",
    "Taryfa — przelew BLIK",
    "Przelew na telefon BLIK w serwisie internetowym: 0 zł.",
    "s. 1",
    1.0,
    url="https://bank.example/blik.pdf",
)
FEE_TABLE = "| Kanał | Opłata |\n|---|---|\n| Serwis internetowy | 0 zł |"
ABSTAIN = "Nie mam tej informacji w dokumentach banku."
ACCOUNTS_TABLE = "| Rodzaj | Produkt |\n|---|---|\n| konta | PKO Konto za Zero |"


class Knowledge:
    def __init__(self, result: SearchResult) -> None:
        self.result = result
        self.queries: list[str] = []

    async def search(self, query: str, **kwargs: Any) -> SearchResult:
        self.queries.append(query)
        return self.result


class Chat:
    def __init__(
        self,
        rules: dict[str, str],
        *replies: dict[str, Any],
        knowledge: SearchResult | None = None,
        channel: str = "text",
    ) -> None:
        self.knowledge = Knowledge(knowledge or SearchResult("no_evidence"))
        ans, self.requests = answerer(*replies)
        default = "banking_general"

        def rule(current: str, history: str) -> tuple[str, float]:
            return next((i for k, i in rules.items() if k in current), default), 0.95

        self.conv = Conversation("c1", channel, "persona", None, owner_account_id="owner")  # type: ignore[arg-type]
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


RULES = {
    "jakie są konta": "product_catalog",
    "koszty": "fees_question",
    "napisz te konta": "reformat_request",
}


def test_reformat_picks_the_last_answer_with_content_not_the_refusal() -> None:
    """Krok 4: lista kont → odmowa o kosztach → „te konta w tabelce” bierze listę kont."""
    chat = Chat(RULES, {"sentences": ["Zestawienie:", ACCOUNTS_TABLE], "sources": [0]})
    chat.turn("a jakie są konta w PKOBp?")
    refusal, _ = chat.turn("koszty przelewow")
    assert refusal[0] == ABSTAIN
    searches = len(chat.knowledge.queries)

    said, _ = chat.turn("okej, a napisz te konta w tabelce")

    doc = json.loads(chat.requests[0]["messages"][-1]["content"])["documents"][0]["text"]
    assert "PKO Konto za Zero" in doc and "Nie mam tej informacji" not in doc
    assert said == ["Zestawienie:", ACCOUNTS_TABLE]
    assert len(chat.knowledge.queries) == searches  # reformat nie szuka
    assert not any("Poprzednia informacja" in s or ABSTAIN in s for s in said)


def test_reformat_with_nothing_but_refusals_is_treated_as_a_new_question() -> None:
    """Krok 4 bez treści w historii: nie powtarzamy odmowy, tylko pytamy Raggera."""
    chat = Chat(
        {"koszty": "fees_question", "te konta": "reformat_request"},
        {"sentences": ["Zestawienie:", TABLE], "sources": [0]},
        knowledge=SearchResult("ok", [Hit("tar", TITLE, "Konto Proste 0 zł.", "s. 1", 1.0)]),
    )
    chat.knowledge.result = SearchResult("no_evidence")
    chat.turn("koszty przelewow")
    chat.knowledge.result = SearchResult(
        "ok", [Hit("tar", TITLE, "Konto Proste 0 zł, Konto Plus 2 zł.", "s. 1", 1.0)]
    )
    before = len(chat.knowledge.queries)

    chat.turn("pokaż te konta w tabelce")

    assert len(chat.knowledge.queries) == before + 1
    assert "tabel" not in chat.knowledge.queries[-1].casefold()


def test_catalog_request_with_table_is_answered_from_the_catalog_as_a_table() -> None:
    """Krok 5: „wszystkie konta w tabelce” to katalog, nie Ragger ani abstain."""
    chat = Chat({"wszystkie konta": "banking_general"})
    said, _ = chat.turn("chce zobaczyć wszystkie konta pko bp w tabelce")
    assert chat.knowledge.queries == [] and chat.requests == []
    table = next(s for s in said if s.startswith("| Rodzaj | Produkt |"))
    assert "| konta | PKO Konto za Zero |" in table
    assert ABSTAIN not in " ".join(said)


def test_catalog_table_is_never_sent_to_the_voice_channel() -> None:
    chat = Chat({"wszystkie konta": "product_catalog"}, channel="voice")
    said, _ = chat.turn("pokaż wszystkie konta w tabelce")
    assert not any("|" in s for s in said)


def test_format_plus_fee_question_is_a_fee_question_with_the_format_for_the_generator() -> None:
    """Krok 6: klasyfikator da „unclear”, a pytanie o opłatę z tabelą idzie do wiedzy."""
    chat = Chat(
        {"tabelk": "unclear"},
        {"sentences": ["Opłaty za przelew BLIK:", FEE_TABLE], "sources": [0]},
        knowledge=SearchResult("ok", [FEE_HIT]),
    )
    said, final = chat.turn("a przygotuj tabelkę dla opłaty za przelew blik")

    assert final.classification.intent == "fees_question"
    assert chat.knowledge.queries and "tabel" not in chat.knowledge.queries[0].casefold()
    assert "blik" in chat.knowledge.queries[0].casefold()
    question = json.loads(chat.requests[0]["messages"][-1]["content"])["question"]
    assert "tabelk" in question  # generator dostaje prośbę o formę
    assert FEE_TABLE in said and "Nie zrozumiałem" not in " ".join(said)


def test_format_word_alone_does_not_become_a_knowledge_question() -> None:
    """Sama „tabelka” bez treści i bez historii nadal nie szuka w Raggerze."""
    chat = Chat({"tabelk": "unclear"})
    chat.turn("tabelka")
    assert chat.knowledge.queries == []
