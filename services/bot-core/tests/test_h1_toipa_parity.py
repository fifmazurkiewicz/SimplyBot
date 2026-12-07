"""H1: parytet SimplyBot ↔ Ragger dla G1 id 1–3, 7, 8 (offline, bez sieci).

Fragmenty to realne wiersze TOiPA PKO BP z lokalnego Raggera, ułożone w kolejności, w jakiej
Ragger je zwrócił: ogólniki przed właściwą pozycją (UUID dokumentów jak w katalogu produktów).
Obserwowalne: zapytanie do Raggera, `top_k` oraz fragmenty, które dostaje odpowiadacz.
"""

import asyncio
from typing import Any

import pytest
from bot_core import products
from bot_core.answer import KnowledgeAnswerer  # noqa: F401  (typ odpowiadacza w TurnDeps)
from bot_core.classifier import Classification
from bot_core.config import Settings
from bot_core.conversations import Conversation
from bot_core.escalation.store import EscalationStore
from bot_core.knowledge import Hit, SearchResult
from bot_core.responder import Reply
from bot_core.turns import FEES_SEARCH_K, TOP_K, TurnDeps, TurnEvent, run_turn

from .test_bot_core_classifier import arguments, classifier, tool_response

PAD = "-0000-0000-0000-000000000000"


def hit(prefix: str, slug: str, text: str, page: int = 1, score: float = 0.5) -> Hit:
    return Hit(prefix + PAD, slug, text, f"{slug}, s. {page}", score)


# --- szum: to, co Ragger stawiał przed właściwą pozycją -------------------------------------
IKE = hit("148bb0a8", "19-dzial-v-rachunek-lokacyjny-ike", "ZA CO POBIERAMY OPŁATY? 0 zł", 1, 0.70)
SKARBONKA = hit("0a404d43", "13-dzial-vii-skarbonka", "1. Prowadzenie rachunku płatniczego 0 zł")
PODSTAWOWY = hit(
    "5cc8a020", "11-dzial-v-podstawowy-rachunek-platniczy", "8. Wypłata gotówki w oddziałach 5 zł"
)
JUNIOR_HEADER = hit(
    "a5f2fb64",
    "22-dzial-ii-karta-debetowa-pko-junior",
    "ZA CO POBIERAMY PROWIZJE LUB OPŁATY? Obsługa karty 5 zł",
)
NAKLEJKI = hit(
    "f11b8a35",
    "23-dzial-iii-karty-debetowe-wycofane",
    "ZA CO POBIERAMY PROWIZJE? Obsługa karty debetowej - opłata miesięczna 0 zł",
)
PROWADZENIE_ROR = hit(
    "b3467c48",
    "04-dzial-i-rachunki-oszczednosciowo-rozliczeniowe",
    "1. Prowadzenie konta - opłata miesięczna 5 zł",
)
SEPA = hit(
    "eff4e806",
    "43-czesc-i-taryfa-prowizji-inteligo",
    "Przelew SEPA 0 zł; SORBNET 30 zł; przelew wewnętrzny 0 zł",
    6,
)

# --- właściwe pozycje TOiPA -----------------------------------------------------------------
KZ_PROWADZENIE = hit(
    "adebaa01", "02-dzial-i-pko-konto-za-zero", "1. Prowadzenie konta - opłata miesięczna | 0 zł"
)
KZ_ATM = hit(
    "adebaa01",
    "02-dzial-i-pko-konto-za-zero",
    "Wypłaty gotówki: 2) wypłata kartą lub BLIKIEM za granicą w bankomatach innych niż nasze "
    "(w tym wypłata z konta na terytorium innego niż Polska kraju EOG) | 0 zł",
    2,
)
ROR_ATM = hit(
    "5e45f73e",
    "05-dzial-i-rachunki-oszczednosciowo-rozliczeniowe",
    "Wypłaty gotówki: 2) wypłata kartą lub BLIKIEM za granicą w bankomatach innych niż nasze "
    "(w tym wypłata z konta na terytorium innego niż Polska kraju EOG) | 0 zł",
    2,
)
FX_INTELIGO = hit(
    "07dd7839",
    "44-czesc-ii-taryfa-inteligo",
    "21. Przewalutowanie transakcji płatniczej kartą Visa w walucie innej niż polska | 3,5%",
    6,
)
FX_JUNIOR = hit(
    "a5f2fb64",
    "22-dzial-ii-karta-debetowa-pko-junior",
    "4. Przewalutowanie transakcji płatniczej kartą Visa w walucie innej niż polska | 2%",
    2,
)
FX_ROR = hit(
    "28834b04",
    "06-dzial-i-rachunki-oszczednosciowo-rozliczeniowe",
    "5. Przewalutowanie transakcji kartą VISA w walucie innej niż PLN | 4% od wartości transakcji",
)
EXPRESS = hit(
    "6bbe81c9",
    "03-dzial-i-rachunki-oszczednosciowo-rozliczeniowe",
    "- 4,99 zł - przelew natychmiastowy w serwisie internetowym i aplikacji mobilnej\n"
    "- 11,99 zł - przelew natychmiastowy w naszych placówkach",
)


class Ragger:
    """Zwraca zawsze te same hity w kolejności Raggera, uciętej do `top_k` (jak /v1/search)."""

    def __init__(self, hits: list[Hit]) -> None:
        self.hits = hits
        self.calls: list[tuple[str, int]] = []

    async def search(
        self, query: str, *, groups: list[str], top_k: int, trace_id: str
    ) -> SearchResult:
        self.calls.append((query, top_k))
        return SearchResult(status="ok", hits=self.hits[:top_k])


class Recorder:
    """Odpowiadacz zapisujący fragmenty, które trafiły do modelu."""

    def __init__(self) -> None:
        self.seen: list[Hit] = []

    def answer(self, result: SearchResult, query: str, **_: Any) -> Reply:
        self.seen = list(result.hits)
        return Reply(sentences=["ok"], citations=list(result.hits[:1]))


class Scripted:
    def __init__(self, classification: Classification) -> None:
        self.classification = classification

    def classify(self, text: str) -> Classification:
        return self.classification


def turn(utterance: str, fee_topic: str, ragger: Ragger) -> tuple[Recorder, Conversation]:
    classification = classifier(
        tool_response(arguments(intents=["fees_question"], slots={"fee_topic": fee_topic}))
    ).classify(utterance)
    conversation = Conversation("synthetic", "text", "persona", None, owner_account_id="owner")
    recorder = Recorder()
    deps = TurnDeps(
        settings=Settings(_env_file=None, environment="test", classifier_backend="stub"),
        classifier=Scripted(classification),
        knowledge=ragger,
        escalation_store=EscalationStore(),
        answerer=recorder,  # type: ignore[arg-type]
    )

    async def run() -> list[TurnEvent]:
        return [e async for e in run_turn(conversation, utterance, deps)]

    asyncio.run(run())
    return recorder, conversation


def received(recorder: Recorder) -> list[tuple[str, int]]:
    return [(h.doc_id[:8], int(h.locator.rsplit("s. ", 1)[1])) for h in recorder.seen]


def test_id1_konto_za_zero_document_beyond_top3_reaches_the_answerer() -> None:
    # Ragger: 3 ogólniki, dokument Konta za Zero dopiero na 4. miejscu (G1 id 1).
    ragger = Ragger([IKE, PODSTAWOWY, SKARBONKA, KZ_PROWADZENIE, PROWADZENIE_ROR])
    recorder, conversation = turn(
        "Ile płacę miesięcznie za prowadzenie Konta za Zero?", "account", ragger
    )

    assert conversation.product_id == "pko_konto_za_zero"
    assert "PKO Konto za Zero" in ragger.calls[0][0]
    assert ragger.calls[0][1] == FEES_SEARCH_K
    assert received(recorder) == [("adebaa01", 1)]


def test_id2_card_to_konto_za_zero_is_still_that_product_and_gets_its_atm_row() -> None:
    mention = products.detect("karta debetowa do Konta za Zero")
    assert mention is not None and mention.product.product_id == "pko_konto_za_zero"
    ragger = Ragger([JUNIOR_HEADER, PODSTAWOWY, PROWADZENIE_ROR, IKE, KZ_ATM])
    recorder, conversation = turn(
        "Ile kosztuje wypłata z bankomatu w Portugalii kartą debetową do Konta za Zero?",
        "atm",
        ragger,
    )

    assert conversation.product_id == "pko_konto_za_zero"
    assert "za granicą" in ragger.calls[0][0]
    assert received(recorder) == [("adebaa01", 2)]


def test_id3_outside_eea_answerer_gets_only_the_atm_row_not_unrelated_card_tariffs() -> None:
    ragger = Ragger([JUNIOR_HEADER, NAKLEJKI, PROWADZENIE_ROR, IKE, ROR_ATM])
    recorder, _ = turn(
        "Jaka jest opłata za wypłatę gotówki z bankomatu poza Europejskim Obszarem Gospodarczym?",
        "atm",
        ragger,
    )

    assert received(recorder) == [("5e45f73e", 2)]


def test_id7_currency_conversion_rows_come_first_and_query_drops_generic_card() -> None:
    ragger = Ragger(
        [NAKLEJKI, PROWADZENIE_ROR, JUNIOR_HEADER, SEPA, FX_INTELIGO, FX_JUNIOR, FX_ROR]
    )
    recorder, _ = turn(
        "Jaka jest prowizja za przewalutowanie płatności kartą w dolarach?", "card", ragger
    )

    query = ragger.calls[0][0]
    assert "przewalutowanie" in query and "kartę" not in query
    assert {h.doc_id[:8] for h in recorder.seen} == {"07dd7839", "a5f2fb64", "28834b04"}
    assert all("rzewalutowanie" in h.text for h in recorder.seen)


def test_id8_express_elixir_row_beats_sepa_sorbnet_and_query_names_the_channel() -> None:
    ragger = Ragger([SEPA, JUNIOR_HEADER, PROWADZENIE_ROR, IKE, EXPRESS])
    recorder, _ = turn(
        "Ile kosztuje przelew natychmiastowy Express Elixir w serwisie internetowym?",
        "transfer",
        ragger,
    )

    assert "Express Elixir" in ragger.calls[0][0] and "serwisie internetowym" in ragger.calls[0][0]
    assert received(recorder)[0] == ("6bbe81c9", 1)
    assert "4,99 zł" in recorder.seen[0].text


@pytest.mark.parametrize(
    "utterance,fee_topic",
    [("Ile kosztuje karta?", "card")],
)
def test_without_matching_evidence_ragger_order_is_kept(utterance: str, fee_topic: str) -> None:
    ragger = Ragger([IKE, SKARBONKA, PODSTAWOWY, JUNIOR_HEADER])
    recorder, _ = turn(utterance, fee_topic, ragger)

    assert [h.doc_id[:8] for h in recorder.seen] == ["148bb0a8", "0a404d43", "5cc8a020"]


def test_non_fee_questions_keep_top_k_3() -> None:
    ragger = Ragger([IKE, SKARBONKA, PODSTAWOWY, JUNIOR_HEADER])
    classification = Classification(
        intent="login_problem", route="knowledge", search_query="Pomoc przy logowaniu"
    )
    conversation = Conversation("synthetic", "text", "persona", None, owner_account_id="owner")
    deps = TurnDeps(
        settings=Settings(_env_file=None, environment="test", classifier_backend="stub"),
        classifier=Scripted(classification),
        knowledge=ragger,
        escalation_store=EscalationStore(),
        answerer=Recorder(),  # type: ignore[arg-type]
    )

    async def run() -> None:
        _ = [e async for e in run_turn(conversation, "nie mogę się zalogować", deps)]

    asyncio.run(run())
    assert ragger.calls[0][1] == TOP_K
