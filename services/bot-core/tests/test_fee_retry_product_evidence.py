"""Regresja P0: „przelew zagraniczny w Koncie za Zero” i „a ile kosztuje sam BLIK?” → odmowa.

Na żywym Raggerze zapytanie z pytania klienta („PKO Konto za Zero a ile kosztuje sam BLIK?”)
nie zwracało fragmentu taryfy Konta za Zero (wiersze „przelew na telefon BLIK 0 zł” i
„Przelewy zagraniczne/walutowe”), choć ten sam fragment wraca na stałą frazę z allowlisty.
Dodatkowo wiersz „opłata za kartę … BLIKIEM (z wyłączeniem przelewów)” udawał dowód opłaty
za przelew BLIK i zawężał odpowiedź do bezużytecznego fragmentu.
"""

import asyncio
import dataclasses
from typing import Any

from bot_core import products
from bot_core.config import Settings
from bot_core.conversations import Conversation
from bot_core.escalation.store import EscalationStore
from bot_core.intent_classifier import fee_details, safe_query
from bot_core.knowledge import Hit, SearchResult
from bot_core.turns import TurnDeps, run_turn

from .decisions_fake import classified
from .test_h1_toipa_parity import IKE, Ragger, Recorder, Scripted

KZ_DOC = "adebaa01-484b-4e39-8a8b-a664afbdb575"
KZ_TARIFF = Hit(
    KZ_DOC,
    "02-dzial-i-pko-konto-za-zero",
    "| 6. Przelewy krajowe: |\n| 1) | przelew na telefon BLIK | 0 zł | x |\n"
    "| 7. | Przelewy zagraniczne/walutowe: |\n"
    "| 2) | a) | Standard, przelew SEPA | 0 zł | 10 zł |",
    "02-dzial-i-pko-konto-za-zero, s. 2",
    0.5,
)
KZ_CARD = Hit(
    KZ_DOC,
    "02-dzial-i-pko-konto-za-zero",
    "| 2. Obsługa karty - opłata miesięczna | 0 zł - gdy zrobisz 5 transakcji kartą lub "
    "BLIKIEM (z wyłączeniem przelewów) 10 zł - w pozostałych przypadkach |",
    "02-dzial-i-pko-konto-za-zero, s. 1",
    0.49,
)
OTHER = Hit("0ecd5051-0000", "18-ror-depozyt", "inna tabela opłat", "18, s. 1", 0.56)


class FlakyRagger(Ragger):
    """Pytanie klienta nie trafia w taryfę produktu; stała fraza z allowlisty — tak."""

    def __init__(self, first: list[Hit], needle: str) -> None:
        super().__init__(first)
        self.needle = needle

    async def search(
        self, query: str, *, groups: list[str], top_k: int, trace_id: str
    ) -> SearchResult:
        self.calls.append((query, top_k))
        hits = [KZ_TARIFF] if self.needle in query.lower() else self.hits
        return SearchResult(status="ok", hits=hits[:top_k])


def _ask(
    ragger: FlakyRagger, utterance: str, slots: dict[str, str]
) -> tuple[Recorder, Conversation]:
    recorder = Recorder()
    conversation = Conversation("kz", "text", "persona", None, owner_account_id="owner")
    conversation.product_id = "pko_konto_za_zero"
    classification = classified(utterance, "fees_question")
    # Czynność może pochodzić z historii dialogu, nie z samej wypowiedzi.
    classification = dataclasses.replace(classification, slots={**classification.slots, **slots})
    deps = TurnDeps(
        settings=Settings(_env_file=None, environment="test", classifier_backend="stub"),
        classifier=Scripted(classification),
        knowledge=ragger,
        escalation_store=EscalationStore(),
        answerer=recorder,  # type: ignore[arg-type]
    )

    async def run() -> list[Any]:
        return [e async for e in run_turn(conversation, utterance, deps)]

    asyncio.run(run())
    return recorder, conversation


def test_blik_follow_up_finds_product_tariff_when_customer_query_misses_it() -> None:
    ragger = FlakyRagger([KZ_CARD, IKE], needle="telefon blik")
    recorder, _ = _ask(
        ragger,
        "a ile kosztuje sam BLIK?",
        {"fee_topic": "transfer"},
    )

    assert any("telefon blik" in q.lower() for q, _ in ragger.calls[1:])
    assert KZ_TARIFF in recorder.seen
    assert "przelew na telefon BLIK" in recorder.seen[0].text


def test_foreign_transfer_finds_product_tariff_when_customer_query_misses_it() -> None:
    ragger = FlakyRagger([OTHER, IKE], needle="zagraniczn")
    recorder, _ = _ask(
        ragger,
        "Ile kosztuje przelew zagraniczny w Koncie za Zero?",
        {"fee_topic": "transfer"},
    )

    assert len(ragger.calls) == 2
    assert KZ_TARIFF in recorder.seen


def test_no_second_search_when_first_result_already_has_product_evidence() -> None:
    ragger = FlakyRagger([KZ_TARIFF, IKE], needle="telefon blik")
    _ask(ragger, "a ile kosztuje sam BLIK?", {"fee_topic": "transfer"})

    assert len(ragger.calls) == 1


def test_card_fee_row_excluding_transfers_is_not_evidence_of_a_blik_transfer_fee() -> None:
    assert not products.has_product_fee_evidence(
        SearchResult(status="ok", hits=[KZ_CARD]),
        products.PRODUCTS["pko_konto_za_zero"],
        ("blik", "transfer"),
    )
    assert products.has_product_fee_evidence(
        SearchResult(status="ok", hits=[KZ_TARIFF]),
        products.PRODUCTS["pko_konto_za_zero"],
        ("blik", "transfer"),
    )


def test_foreign_transfer_wording_is_recognised_and_queried_with_tariff_phrase() -> None:
    assert fee_details("Ile kosztuje przelew zagraniczny?") == ("abroad",)
    query = safe_query(
        {"fee_topic": "transfer", "fee_detail": "abroad"},
        product_id="pko_konto_za_zero",
    )
    assert "banków zagranicznych" in query
    # ATM za granicą zachowuje dotychczasową frazę.
    atm = safe_query({"fee_topic": "atm", "fee_detail": "abroad"})
    assert "za granicą" in atm
