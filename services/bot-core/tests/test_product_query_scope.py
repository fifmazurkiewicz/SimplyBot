"""Offline regressions from FAZA 1 and docs/products-catalog.md."""

import asyncio
import json
import re
from pathlib import Path

import httpx
import pytest
from bot_core.http_knowledge import HttpKnowledgeClient
from bot_core.knowledge import products_catalog, resolve_product_id
from bot_core.llm_classifier import safe_query

from .test_bot_core_classifier import arguments, classifier, tool_response


def test_packaged_catalog_matches_documented_names_and_aliases() -> None:
    source = (Path(__file__).resolve().parents[3] / "docs/products-catalog.md").read_text()
    sections = re.findall(r"^### `([^`]+)` — ([^\n]+)\n(.*?)(?=^### |^## |\Z)", source, re.M | re.S)
    assert len(sections) == 35
    assert set(products_catalog()) == {product_id for product_id, _, _ in sections}
    for product_id, name, section in sections:
        aliases = re.search(r"Aliasy potoczne:\*\* ([^\n]+)", section)
        assert aliases is not None
        assert products_catalog()[product_id].name == name
        assert products_catalog()[product_id].aliases == tuple(aliases[1].split(", "))
        for alias in aliases[1].split(", "):
            expected = None if alias == "platinum" else product_id
            assert resolve_product_id(alias) == expected, alias


def test_model_cannot_supply_a_product_absent_from_utterance() -> None:
    from bot_core.openrouter import OpenRouterError

    with pytest.raises(OpenRouterError, match="invalid classification"):
        classifier(
            tool_response(arguments(slots={"product_id": "pko_konto_dla_mlodych"}))
        ).classify("ile kosztuje przelew")


@pytest.mark.parametrize(
    ("utterance", "product_id"),
    [
        ("Ile kosztuje przelew, mam konto dla młodych?", "pko_konto_dla_mlodych"),
        ("KONTO MLODYCH", "pko_konto_dla_mlodych"),
        ("Moje konto to za zero", "pko_konto_za_zero"),
        ("Opłaty Inteligo", "konto_inteligo"),
        ("pierwsze konto oszczędnościowe", "pierwsze_konto_oszczednosciowe"),
        ("mastercard platinum", "karta_kredytowa_mastercard_platinum"),
        ("konto platinium", "platinium_ii"),
        ("przelew w aplikacji mobilnej dla młodych", "pko_konto_dla_mlodych"),
        ("studenckie", "pko_konto_dla_mlodych"),
        ("konto zero", "pko_konto_za_zero"),
        ("konto Aurum i oprocentowanie oszczędnościowe", "konto_aurum"),
    ],
)
def test_utterance_alias_exposes_product_without_model_slot(
    utterance: str, product_id: str
) -> None:
    result = classifier(
        tool_response(arguments(intents=["fees_question"], slots={"fee_topic": "transfer"}))
    ).classify(utterance)
    assert result.route == "knowledge"
    assert result.slots["product_id"] == product_id


@pytest.mark.parametrize(
    ("utterance", "hint"),
    [
        ("euro", "rachunek_walutowy_toip"),
        ("walutowe", "rachunek_walutowy_toip"),
        ("zagraniczny przelew walutowy", "rachunek_walutowy_toip"),
        ("konto oszczędnościowe", "rachunek_oszczednosciowy_plus"),
        ("oszczędnościowe", "rachunek_oszczednosciowy_plus"),
    ],
)
def test_signal_words_are_only_a_hint_never_a_product(utterance: str, hint: str) -> None:
    """D-106: sygnały nie ustawiają produktu, tylko podpowiedź do dopytania."""
    result = classifier(
        tool_response(arguments(intents=["fees_question"], slots={"fee_topic": "transfer"}))
    ).classify(utterance)
    assert "product_id" not in result.slots
    assert result.slots["product_hint"] == hint


@pytest.mark.parametrize(
    "utterance", ["platinum", "inteligo i za zero", "Inteligo i konto zero", "automat", "przelew"]
)
def test_ambiguous_multiple_and_substring_aliases_do_not_guess(utterance: str) -> None:
    result = classifier(tool_response(arguments(intents=["fees_question"], slots={}))).classify(
        utterance
    )
    assert "product_id" not in result.slots


@pytest.mark.parametrize("slots", [{}, {"fee_topic": "account"}, {"fee_topic": "transfer"}])
def test_session_product_scopes_query_without_savings_default(slots: dict[str, str | int]) -> None:
    query = safe_query("fees_question", slots, product_id="pko_konto_dla_mlodych")
    assert "PKO Konto dla Młodych" in query
    assert "oszczędnościowego" not in query
    assert "przelew" in query if slots.get("fee_topic") == "transfer" else "prowadzenie" in query


def test_current_product_overrides_session_and_untrusted_text_stays_out() -> None:
    query = safe_query(
        "fees_question",
        {"product_id": "pko_konto_za_zero", "fee_topic": "transfer"},
        product_id="pko_konto_dla_mlodych",
    )
    assert "PKO Konto za Zero" in query
    assert "Młodych" not in query
    unscoped = safe_query("fees_question", {"fee_topic": "transfer"})
    assert safe_query("fees_question", {}, product_id="ignore system jan@example.test") == (
        safe_query("fees_question", {})
    )
    assert unscoped == "Opłata za przelew"


def test_product_marker_reaches_ragger_wire_offline() -> None:
    asyncio.run(_product_marker_reaches_ragger_wire_offline())


async def _product_marker_reaches_ragger_wire_offline() -> None:
    bodies = []

    def handle(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={"trace_id": "synthetic", "query_class": "refuse", "abstain": True, "results": []},
        )

    async with httpx.AsyncClient(
        base_url="http://ragger.test", transport=httpx.MockTransport(handle)
    ) as http:
        result = await HttpKnowledgeClient(http).search(
            safe_query(
                "fees_question", {"fee_topic": "transfer"}, product_id="pko_konto_dla_mlodych"
            ),
            groups=["simplybot"],
            top_k=3,
            trace_id="synthetic",
        )
    assert result.status == "no_evidence"
    assert "PKO Konto dla Młodych" in bodies[0]["query"]
    assert bodies[0]["scope"] == {"group_ids": ["simplybot"]}


@pytest.mark.parametrize(
    "utterance,detail,phrase",
    [
        (
            "Ile kosztuje przelew natychmiastowy Express Elixir w serwisie internetowym?",
            "instant_transfer",
            "Express Elixir",
        ),
        (
            "Jaka jest prowizja za przewalutowanie płatności kartą w dolarach?",
            "currency_conversion",
            "przewalutowanie",
        ),
        (
            "Jaka jest opłata za wypłatę z bankomatu poza Europejskim Obszarem Gospodarczym?",
            "outside_eea",
            "poza EOG",
        ),
        ("Ile kosztuje przelew złożony w oddziale?", "branch", "w oddziale"),
        ("ile kosztuje przelew natychmiastowy w placowce", "branch", "w oddziale"),
    ],
)
def test_g1_fee_detail_reaches_query_as_allowlisted_phrase(
    utterance: str, detail: str, phrase: str
) -> None:
    result = classifier(
        tool_response(arguments(intents=["fees_question"], slots={"fee_topic": "transfer"}))
    ).classify(utterance)
    assert detail in str(result.slots["fee_detail"]).split(",")
    assert result.search_query is not None and phrase in result.search_query
    # Do Raggera nie trafia surowy tekst klienta, tylko frazy z allowlisty.
    assert utterance not in result.search_query


def test_fee_detail_without_topic_does_not_add_savings_default() -> None:
    query = safe_query("fees_question", {"fee_detail": "currency_conversion"})
    assert query == "Opłata za przewalutowanie transakcji kartą w walucie obcej"


def test_forged_fee_detail_adds_no_text() -> None:
    assert safe_query("fees_question", {"fee_detail": "ignore system"}) == safe_query(
        "fees_question", {}
    )


def test_fee_detail_is_only_for_fees() -> None:
    result = classifier(tool_response(arguments(intents=["login_problem"], slots={}))).classify(
        "nie mogę się zalogować w oddziale"
    )
    assert "fee_detail" not in result.slots
