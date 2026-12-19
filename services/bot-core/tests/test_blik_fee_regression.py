"""Regresja: „ile kosztuje przelew BLIK w Koncie za Zero?” (czat tekstowy, 2 tury).

Zgłoszenie właściciela: bot odpowiadał „Nie mam tej informacji”, choć TOiPA ma wiersz
„przelew na telefon BLIK — 0 zł”. Przyczyna: zapytanie do Raggera budowane jest wyłącznie z
allowlisty, w której nie było BLIK, więc szło „Opłata za przelew” i Ragger zwracał ogólne
tabele z działów oszczędnościowych. Fragmenty to realny wiersz TOiPA z lokalnego Raggera.
"""

import asyncio
from typing import Any

from bot_core import products
from bot_core.config import Settings
from bot_core.conversations import Conversation
from bot_core.escalation.store import EscalationStore
from bot_core.knowledge import Hit, SearchResult
from bot_core.llm_classifier import fee_details, safe_query
from bot_core.turns import TurnDeps, run_turn

from .test_bot_core_classifier import arguments, classifier, tool_response
from .test_h1_toipa_parity import IKE, SKARBONKA, Ragger, Recorder, Scripted, hit

KZ_BLIK = Hit(
    "adebaa01-484b-4e39-8a8b-a664afbdb575",  # prawdziwy UUID dokumentu z katalogu produktów
    "02-dzial-i-pko-konto-za-zero",
    "Przelewy:\n| 1) | przelew na telefon BLIK | 0 zł |\n| 2) | przelew wewnętrzny | 0 zł |",
    "02-dzial-i-pko-konto-za-zero, s. 2",
    0.66,
)
ROR_BLIK = hit("3c720a84", "02-dzial-i-rachunki-oszczednosciowo", KZ_BLIK.text, 2, 0.66)


class BlikAwareRagger(Ragger):
    """Jak prawdziwy Ragger: wiersz BLIK dostaje się do wyników tylko, gdy zapytanie ma BLIK."""

    async def search(
        self, query: str, *, groups: list[str], top_k: int, trace_id: str
    ) -> SearchResult:
        self.calls.append((query, top_k))
        hits: list[Hit] = [ROR_BLIK, KZ_BLIK, SKARBONKA] if "blik" in query.lower() else self.hits
        return SearchResult(status="ok", hits=hits[:top_k])


def _talk(utterances: list[str]) -> tuple[Recorder, BlikAwareRagger, Conversation, list[str]]:
    ragger = BlikAwareRagger([IKE, SKARBONKA])
    recorder = Recorder()
    conversation = Conversation("blik", "text", "persona", None, owner_account_id="owner")
    said: list[str] = []
    for utterance in utterances:
        # Model (jak w produkcji) rozpoznaje temat „transfer”, ale nie przenosi BLIK do zapytania.
        classification = classifier(
            tool_response(arguments(intents=["fees_question"], slots={"fee_topic": "transfer"}))
        ).classify(utterance)
        deps = TurnDeps(
            settings=Settings(_env_file=None, environment="test", classifier_backend="stub"),
            classifier=Scripted(classification),
            knowledge=ragger,
            escalation_store=EscalationStore(),
            answerer=recorder,  # type: ignore[arg-type]
        )

        async def run(text: str = utterance, d: TurnDeps = deps) -> list[Any]:
            return [e async for e in run_turn(conversation, text, d)]

        events = asyncio.run(run())
        said.append(" ".join(e.text or "" for e in events if e.kind == "sentence"))
    return recorder, ragger, conversation, said


def test_blik_reaches_the_ragger_query_and_the_konto_za_zero_row_reaches_the_answerer() -> None:
    recorder, ragger, conversation, _ = _talk(["ile kosztuje przelew blik w koncie za zero?"])

    assert conversation.product_id == "pko_konto_za_zero"
    query = ragger.calls[0][0]
    # Pytanie już wskazuje produkt („w koncie za zero”): nazwy nie dublujemy w zapytaniu.
    assert "blik" in query.lower() and "za zero" in query.lower()
    assert query.lower().count("za zero") == 1
    # Odpowiadacz dostaje tylko dokumenty produktu (nie ogólnik), z wierszem BLIK na czele.
    assert {h.doc_id[:8] for h in recorder.seen} <= {"adebaa01", "3c720a84"}
    assert "przelew na telefon BLIK" in recorder.seen[0].text


def test_follow_up_about_blik_alone_keeps_product_and_asks_for_blik_again() -> None:
    recorder, ragger, conversation, said = _talk(
        ["ile kosztuje przelew blik w koncie za zero?", "a ile kosztuje sam blik?"]
    )

    assert conversation.product_id == "pko_konto_za_zero"
    assert len(ragger.calls) == 2
    follow_up = ragger.calls[1][0]
    assert "blik" in follow_up.lower() and "PKO Konto za Zero" in follow_up
    assert {h.doc_id[:8] for h in recorder.seen} <= {"adebaa01", "3c720a84"}
    assert all("Nie mam tej informacji" not in text for text in said)


def test_blik_is_an_allowlisted_phrase_not_forwarded_user_text() -> None:
    assert fee_details("A ile kosztuje SAM Blik?") == ("blik",)
    assert fee_details("przelew na kartę") == ()
    query = safe_query(
        "fees_question",
        {"fee_topic": "transfer", "fee_detail": "blik"},
        product_id="pko_konto_za_zero",
    )
    assert "przelew na telefon BLIK" in query
    assert "przelew przelew" not in query.lower()
    # Bez tematu fraza nie dostaje martwego „Opłata za na telefon”.
    no_topic = safe_query("fees_question", {"fee_detail": "blik"})
    assert no_topic == "Opłata za przelew na telefon BLIK"


def test_blik_evidence_puts_the_blik_row_first() -> None:
    result = SearchResult(status="ok", hits=[IKE, SKARBONKA, KZ_BLIK])
    reordered = products.prefer_detail_hits(result, ("blik", "transfer"))
    assert reordered.hits[0] is KZ_BLIK


def test_blik_cash_withdrawal_is_not_turned_into_a_phone_transfer_query() -> None:
    result = classifier(
        tool_response(arguments(intents=["fees_question"], slots={"fee_topic": "atm"}))
    ).classify("ile kosztuje wypłata z bankomatu BLIKIEM za granicą w koncie za zero?")
    assert "BLIK" not in (result.search_query or "")
    assert "fee_detail" not in result.slots or "blik" not in str(result.slots["fee_detail"])
