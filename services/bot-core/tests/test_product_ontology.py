"""Słownik produktów (SB-ontology-product-id): stałe `product_id`, powiązanie z Raggerem
wyłącznie przez pola kontraktu /v1/search (ADR 0002), bez identyfikatorów indeksu."""

import json
import re
from importlib import resources
from typing import Any

from bot_core import knowledge, products
from bot_core.knowledge import Hit
from bot_core.llm_classifier import safe_query

ID = re.compile(r"^[a-z][a-z0-9_]*$")
TYPES = {
    "ROR", "oszczędnościowy", "walutowy", "karta", "kredyt",
    "ubezpieczenie", "inwestycje", "kanał",
}  # fmt: skip
MLODZI = "pko_konto_dla_mlodych"


def _rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = json.loads(
        resources.files("bot_core.fixtures").joinpath("products.json").read_text("utf-8")
    )
    return rows


def test_product_ids_are_unique_stable_slugs_with_known_types() -> None:
    rows = _rows()
    ids = [r["product_id"] for r in rows]
    assert len(ids) == len(set(ids))
    assert all(ID.match(i) for i in ids)
    assert {r["type"] for r in rows} <= TYPES


def test_dictionary_holds_no_ragger_index_identifiers() -> None:
    """ADR 0002: ani doc_id, ani nazwy plików; powiązanie to frazy z treści odpowiedzi."""
    for row in _rows():
        assert "doc_ids" not in row and row["markers"], row["product_id"]
        assert not any(
            m.endswith(".pdf") or re.fullmatch(r"[0-9a-f]{8}", m) for m in row["markers"]
        )


def test_classifier_and_router_share_one_product_list() -> None:
    assert set(knowledge.products_catalog()) == set(products.PRODUCTS)
    extra = {*knowledge._PRODUCT_ALIASES, *knowledge._PRODUCT_SIGNALS}
    assert extra <= set(products.PRODUCTS)


def test_unknown_product_id_from_classifier_adds_nothing_to_query() -> None:
    plain = safe_query("fee_inquiry", {"fee_topic": "przelew"})
    assert safe_query("fee_inquiry", {"fee_topic": "przelew", "product_id": "zmyslony"}) == plain


def test_hit_is_matched_by_contract_content_not_by_doc_id() -> None:
    product = products.PRODUCTS[MLODZI]
    by_text = Hit("anything", "06-dzial-i", "Tabela nr 5. Przelew krajowy 0 zł", "TOiP, s. 2", 0.9)
    by_name = Hit("zzz", "slug", "Opłaty", "PKO Konto dla Młodych, s. 1", 0.9)
    other = Hit(MLODZI, "slug", "Tabela nr 50. Przelew", "TOiP, s. 9", 0.9)
    assert products._is_product_doc(by_text, product)
    assert products._is_product_doc(by_name, product)
    assert not products._is_product_doc(other, product)  # doc_id nie ma znaczenia; 50 ≠ 5
