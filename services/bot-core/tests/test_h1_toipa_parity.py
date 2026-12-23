"""H1: parytet SimplyBot ↔ Ragger dla G1 id 1–3, 7, 8 (offline, bez sieci).

Fragmenty to realne wiersze TOiPA PKO BP z lokalnego Raggera, ułożone w kolejności, w jakiej
Ragger je zwrócił: ogólniki przed właściwą pozycją (UUID dokumentów jak w katalogu produktów).
Obserwowalne: zapytanie do Raggera, `top_k` oraz fragmenty, które dostaje odpowiadacz.
"""

import asyncio
import dataclasses
from typing import Any

from bot_core import products
from bot_core.answer import KnowledgeAnswerer  # noqa: F401  (typ odpowiadacza w TurnDeps)
from bot_core.classifier import Classification
from bot_core.config import Settings
from bot_core.conversations import Conversation
from bot_core.escalation.store import EscalationStore
from bot_core.knowledge import Hit, SearchResult
from bot_core.responder import Reply
from bot_core.turns import FEES_SEARCH_K, TurnDeps, TurnEvent, run_turn

from .decisions_fake import classified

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
    "Wypłaty gotówki:\n| 2) | wypłata kartą lub BLIKIEM za granicą w bankomatach innych niż nasze "
    "(w tym wypłata z konta na terytorium innego niż Polska kraju EOG) | 0 zł |",
    2,
)
ROR_ATM = hit(
    "5e45f73e",
    "05-dzial-i-rachunki-oszczednosciowo-rozliczeniowe",
    "Wypłaty gotówki:\n| 2) | wypłata kartą lub BLIKIEM za granicą w bankomatach innych niż nasze "
    "(w tym wypłata z konta na terytorium innego niż Polska kraju EOG) | 0 zł |",
    2,
)
FX_INTELIGO = hit(
    "07dd7839",
    "44-czesc-ii-taryfa-inteligo",
    "| 21. | Przewalutowanie transakcji płatniczej kartą Visa w walucie innej niż polska | 3,5%",
    6,
)
FX_JUNIOR = hit(
    "a5f2fb64",
    "22-dzial-ii-karta-debetowa-pko-junior",
    "| 4. | Przewalutowanie transakcji płatniczej kartą Visa w walucie innej niż polska | 2%",
    2,
)
FX_ROR = hit(
    "28834b04",
    "06-dzial-i-rachunki-oszczednosciowo-rozliczeniowe",
    "| 5. | Przewalutowanie transakcji kartą VISA w walucie innej niż PLN | 4% od wartości |",
)
JUNIOR_ATM = hit(
    "a5f2fb64",
    "22-dzial-ii-karta-debetowa-pko-junior",
    "3. Wypłata gotówki za granicą (w tym transgraniczne transakcje płatnicze):\n"
    "| 1) | w bankomatach innych niż PKO BP S.A. - za każdą transakcję | 5 zł |",
)
INTELIGO_ATM = hit(
    "07dd7839",
    "44-czesc-ii-taryfa-inteligo",
    "| 28. | Wypłata gotówki w bankomatach za granicą | każdorazowo | 3,5% nie mniej niż 5 |",
    7,
)
ROR_ATM_06 = hit("28834b04", ROR_ATM.title, ROR_ATM.text, 2)
EXPRESS_04 = hit(
    "b3467c48",
    "04-dzial-i-rachunki-oszczednosciowo-rozliczeniowe",
    "- 4,99 zł - przelew natychmiastowy w serwisie internetowym i aplikacji mobilnej",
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


def turn(
    utterance: str,
    fee_topic: str,
    ragger: Ragger,
    *,
    product_id: str | None = None,
    slots: dict[str, Any] | None = None,
) -> tuple[Recorder, Conversation, str]:
    classification = classified(utterance, "fees_question")
    classification = dataclasses.replace(
        classification,
        slots={**classification.slots, "fee_topic": fee_topic, **(slots or {})},
    )
    conversation = Conversation("synthetic", "text", "persona", None, owner_account_id="owner")
    conversation.product_id = product_id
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

    events = asyncio.run(run())
    return recorder, conversation, " ".join(e.text or "" for e in events if e.kind == "sentence")


def received(recorder: Recorder) -> list[tuple[str, int]]:
    return [(h.doc_id[:8], int(h.locator.rsplit("s. ", 1)[1])) for h in recorder.seen]


def test_id1_konto_za_zero_document_beyond_top3_reaches_the_answerer() -> None:
    # Ragger: 3 ogólniki, dokument Konta za Zero dopiero na 4. miejscu (G1 id 1).
    ragger = Ragger([IKE, PODSTAWOWY, SKARBONKA, KZ_PROWADZENIE, PROWADZENIE_ROR])
    recorder, conversation, _ = turn(
        "Ile płacę miesięcznie za prowadzenie Konta za Zero?", "account", ragger
    )

    assert conversation.product_id == "pko_konto_za_zero"
    assert conversation.product_source is not None
    assert conversation.product_source["kind"] == "explicit_utterance"
    assert conversation.product_source["product_id"] == "pko_konto_za_zero"
    assert isinstance(conversation.product_source["turn"], int)
    assert "Konta za Zero" in ragger.calls[0][0]
    assert ragger.calls[0][1] == FEES_SEARCH_K
    assert received(recorder) == [("adebaa01", 1)]


def test_id2_card_plus_account_is_two_mentions_so_bot_asks_and_does_not_search() -> None:
    """D-106: „karta debetowa do Konta za Zero” nie zwija się w jeden produkt."""
    mentioned = products.mentions("karta debetowa do Konta za Zero")
    assert mentioned.ambiguous and products.detect("karta debetowa do Konta za Zero") is None
    ragger = Ragger([KZ_ATM])
    recorder, conversation, said = turn(
        "Ile kosztuje wypłata z bankomatu w Portugalii kartą debetową do Konta za Zero?",
        "atm",
        ragger,
    )

    assert conversation.product_id is None
    assert conversation.mentioned_products == ["pko_konto_za_zero", products.GENERIC_DEBIT_CARD]
    assert "PKO Konto za Zero" in said and "karta debetowa" in said and "o jaką" in said
    assert ragger.calls == [] and recorder.seen == []


def test_id3_no_product_and_fee_differs_per_product_asks_instead_of_guessing() -> None:
    ragger = Ragger([ROR_ATM, JUNIOR_ATM, INTELIGO_ATM, JUNIOR_HEADER])
    recorder, conversation, said = turn(
        "Jaka jest opłata za wypłatę gotówki z bankomatu poza Europejskim Obszarem Gospodarczym?",
        "atm",
        ragger,
    )

    assert not ragger.calls  # D-112 / M1: dla wypłaty poza EOG najpierw ustalamy produkt.
    assert recorder.seen == [] and "Opłaty zależą od konkretnego produktu" in said
    assert "0 zł" not in said and "5 zł" not in said


def test_generic_foreign_atm_fee_identical_in_every_product_is_answered() -> None:
    ragger = Ragger([ROR_ATM, ROR_ATM_06])
    recorder, _, _ = turn(
        "Jaka jest opłata za wypłatę gotówki z bankomatu za granicą?",
        "atm",
        ragger,
    )

    assert received(recorder) == [("5e45f73e", 2), ("28834b04", 2)]


def test_id7_conversion_fee_differs_per_product_asks_not_4_percent_guess() -> None:
    ragger = Ragger([NAKLEJKI, FX_ROR, FX_JUNIOR, FX_INTELIGO])
    recorder, conversation, said = turn(
        "Jaka jest prowizja za przewalutowanie płatności kartą w dolarach?", "card", ragger
    )

    assert ragger.calls == []
    assert recorder.seen == [] and conversation.product_id is None
    assert "4%" not in said and "Opłaty zależą od konkretnego produktu" in said


def test_id8_express_elixir_identical_in_every_account_is_answered_with_its_row() -> None:
    ragger = Ragger([SEPA, JUNIOR_HEADER, PROWADZENIE_ROR, EXPRESS, EXPRESS_04])
    recorder, _, _ = turn(
        "Ile kosztuje przelew natychmiastowy Express Elixir w serwisie internetowym?",
        "transfer",
        ragger,
    )

    assert "Express Elixir" in ragger.calls[0][0] and "serwisie internetowym" in ragger.calls[0][0]
    assert received(recorder)[0] == ("6bbe81c9", 1)
    assert "4,99 zł" in recorder.seen[0].text


def test_generic_debit_card_is_a_category_not_a_product() -> None:
    ragger = Ragger([FX_ROR])
    recorder, conversation, said = turn("Ile kosztuje karta debetowa?", "card", ragger)

    assert conversation.product_id is None and ragger.calls == []
    assert "Kart debetowych jest kilka" in said


def test_generic_debit_card_with_unknown_brand_still_asks_which_card() -> None:
    mentioned = products.mentions("karta debetowa mastercard")
    assert mentioned.category_only and products.detect("karta debetowa mastercard") is None


def test_signal_euro_never_sets_product_only_hints_in_the_question() -> None:
    assert products.detect("ile kosztuje przelew w euro") is None
    ragger = Ragger([])
    recorder, conversation, said = turn("ile kosztuje przelew w euro", "account", ragger)

    assert conversation.product_id is None and conversation.product_source is None
    assert "Czy chodzi o" in said and "alut" in said
    assert ragger.calls == []


def test_new_ambiguous_mention_clears_earlier_session_product() -> None:
    ragger = Ragger([])
    _, conversation, said = turn(
        "a karta debetowa do konta dla młodych?",
        "atm",
        ragger,
        product_id="pko_konto_za_zero",
    )

    assert conversation.product_id is None and "Wspominasz o kilku produktach" in said


def test_new_explicit_single_product_overrides_earlier_one() -> None:
    ragger = Ragger([KZ_PROWADZENIE])
    _, conversation, _ = turn(
        "a ile za prowadzenie Konta za Zero?",
        "account",
        ragger,
        product_id="pko_konto_dla_mlodych",
    )

    assert conversation.product_id == "pko_konto_za_zero"


def test_with_session_product_hits_keep_ragger_order_when_no_evidence() -> None:
    ragger = Ragger([IKE, SKARBONKA, PODSTAWOWY, JUNIOR_HEADER])
    recorder, _, _ = turn("Ile kosztuje karta?", "card", ragger, product_id="pko_konto_za_zero")

    assert [h.doc_id[:8] for h in recorder.seen] == [
        "148bb0a8",
        "0a404d43",
        "5cc8a020",
        "a5f2fb64",
    ]


def test_non_fee_questions_ask_ragger_for_answer_max_docs() -> None:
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
    assert ragger.calls[0][1] == Settings().answer_max_docs


def test_identical_fee_exception_ignores_fragments_that_state_no_amount() -> None:
    """Przewodnik bankowości wspomina przelew natychmiastowy bez kwoty — nie zaprzecza taryfom."""
    guide = hit(
        "0feea839",
        "bankowosc-elektroniczna--przewodnik",
        "Jeśli wybierzesz przelew natychmiastowy w serwisie internetowym, środki dotrą od razu.",
        1,
    )
    keys = ("instant_transfer", "online", "transfer")

    assert products.fees_identical([EXPRESS, EXPRESS_04, guide], keys)
    assert not products.fees_identical([guide], keys)  # sam fragment bez kwoty nic nie dowodzi


def test_identical_fee_exception_uses_narrowest_row_per_document() -> None:
    """Drugi fragment tego samego dokumentu to tabela zbiorcza (kilka stawek) — nie przeszkadza."""
    summary = hit(
        "b3467c48",
        EXPRESS_04.title,
        "| 25. | Express Elixir natychmiastowy, serwis internetowy | 4,99 zł | 11,99 zł |",
        2,
    )
    keys = ("instant_transfer", "online", "transfer")

    assert products.fees_identical([EXPRESS, EXPRESS_04, summary], keys)
    assert not products.fees_identical([FX_ROR, FX_JUNIOR], ("currency_conversion",))


def test_fee_evidence_from_general_tariff_only_needs_no_product_clarification() -> None:
    """golden20 (d): stawka z ogólnej taryfy przelewów nie wymaga dopytania o produkt."""
    keys = ("instant_transfer", "online", "transfer")

    assert products.fee_evidence_is_general_only([EXPRESS, EXPRESS_04], keys)
    # Dowód także z dokumentu produktu (Inteligo): stawki mogą się różnić → nadal dopytujemy.
    assert not products.fee_evidence_is_general_only([EXPRESS, INTELIGO_ATM], ("atm", "abroad"))
    assert not products.fee_evidence_is_general_only([], keys)
    assert not products.fee_evidence_is_general_only([EXPRESS], ())  # brak wzorców = brak dowodu
