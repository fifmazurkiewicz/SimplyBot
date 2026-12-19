"""SB-CITATION-MIGRATION: pola cytatu Raggera (RG-CITATION-SCHEMA) obok starych, zgodnie wstecz.

Kontrakt źródłowy: Ragger PR #247 (`chunk_id`, `page`, `page_end`, `section`, `content_hash`,
`source.url`; `source.label` tylko do wyświetlania). Pin kontraktu w repo zostanie odświeżony po
merge'u tego PR-a w Raggerze; kod akceptuje obie wersje odpowiedzi.
"""

import asyncio
import hashlib
from typing import Any

import httpx
import pytest
from bot_core.conversations import CitationRef, citation_payload
from bot_core.knowledge import Hit
from bot_core.ragger_client import HttpRaggerClient

TABLE = (
    "| Czynność | Opłata |\n|---|---|\n"
    "| przelew na telefon BLIK | 0 zł |\n| przelew SORBNET | 45 zł |"
)


def _fragment(**changes: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "rank": 1,
        "chunk_id": "c-1",
        "doc_id": "doc-tariff",
        "title": "Taryfa opłat",
        "page": 4,
        "page_end": 6,
        "section": "6. Przelewy krajowe",
        "content_hash": hashlib.sha256(TABLE.encode()).hexdigest(),
        "text": TABLE,
        "score": 0.5,
        "source": {"label": "Taryfa opłat, s. 4", "url": "https://example.invalid/tariff.pdf"},
    }
    row.update(changes)
    return row


def _search(rows: list[dict[str, Any]]) -> Any:
    body = {"trace_id": "t", "query_class": "retrieve", "abstain": False, "results": rows}

    async def run() -> Any:
        async with httpx.AsyncClient(
            base_url="https://ragger.invalid",
            transport=httpx.MockTransport(lambda request: httpx.Response(200, json=body)),
        ) as http:
            return await HttpRaggerClient(http).search(
                "opłata", groups=["simplybot"], top_k=3, trace_id="x"
            )

    return asyncio.run(run())


def test_new_citation_fields_are_carried_to_the_hit_and_label_stays_display_only() -> None:
    result = _search([_fragment()])

    (hit,) = result.hits
    assert (hit.chunk_id, hit.page, hit.page_end, hit.section) == (
        "c-1",
        4,
        6,
        "6. Przelewy krajowe",
    )
    assert hit.content_hash == hashlib.sha256(TABLE.encode()).hexdigest()
    assert hit.url == "https://example.invalid/tariff.pdf"
    assert hit.locator == "Taryfa opłat, s. 4"  # etykieta bez zmian: nie budujemy jej z pól


def test_table_fragment_text_is_kept_intact_for_the_answerer() -> None:
    (hit,) = _search([_fragment()]).hits

    assert hit.text == TABLE


def test_older_ragger_without_new_fields_still_works() -> None:
    legacy = {
        "doc_id": "d",
        "title": "Stary dokument",
        "text": "Opłata 5 zł.",
        "score": 0.1,
        "source": {"label": "Stary dokument, s. 2"},
    }

    (hit,) = _search([legacy]).hits

    assert (hit.chunk_id, hit.page, hit.page_end, hit.section, hit.content_hash, hit.url) == (
        None,
        None,
        None,
        None,
        None,
        None,
    )
    assert citation_payload(hit) == {
        "doc_id": "d",
        "title": "Stary dokument",
        "locator": "Stary dokument, s. 2",
    }


@pytest.mark.parametrize(
    "changes",
    [
        {"content_hash": "not-a-hash"},
        {"content_hash": "A" * 64},  # kontrakt: małe litery hex
        {"page": 0},
        {"page_end": -1},
    ],
)
def test_malformed_citation_fields_make_the_response_unavailable(changes: dict[str, Any]) -> None:
    result = _search([_fragment(**changes)])

    assert result.status == "unavailable" and result.hits == []


def test_citation_payload_adds_structured_keys_only_when_known() -> None:
    (hit,) = _search(
        [_fragment(page_end=None, section=None, source={"label": "Taryfa opłat"})]
    ).hits

    payload = citation_payload(hit)

    assert payload["page"] == 4 and "page_end" not in payload and "section" not in payload
    assert set(payload) == {"doc_id", "title", "locator", "chunk_id", "page", "content_hash"}
    assert citation_payload(CitationRef.from_hit(hit)) == payload


def test_reindexed_document_is_a_different_version_of_the_same_citation() -> None:
    old = _search([_fragment()]).hits[0]
    new_text = TABLE.replace("45 zł", "50 zł")
    new = _search(
        [_fragment(text=new_text, content_hash=hashlib.sha256(new_text.encode()).hexdigest())]
    ).hits[0]

    assert (old.doc_id, old.page, old.locator) == (new.doc_id, new.page, new.locator)
    assert old.content_hash != new.content_hash
    assert citation_payload(old)["content_hash"] != citation_payload(new)["content_hash"]


def test_fake_knowledge_hits_have_no_structured_fields_and_serialize_like_before() -> None:
    hit = Hit("d", "Tytuł", "treść", "Tytuł, s. 1", 1.0)

    assert citation_payload(hit) == {"doc_id": "d", "title": "Tytuł", "locator": "Tytuł, s. 1"}
