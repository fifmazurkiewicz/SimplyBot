"""SB-doc-titles-dates: Ragger kontrakt 2.1.0 — title w /v1/search, daty i title w dokumentach.

Oczekiwania z kontraktu `contracts/search.openapi.yaml` (2.1.0), nie z implementacji.
"""

from __future__ import annotations

import asyncio
from typing import Any

import httpx
import pytest
from bot_core.group_documents import FakeGroupDocuments, _map_list_item, item_payload
from bot_core.knowledge import humanize_title
from bot_core.ragger_client import HttpRaggerClient
from bot_core.turns import KNOWLEDGE_GROUPS


def _body(title: str, label: str) -> dict[str, Any]:
    return {
        "trace_id": "t",
        "query_class": "retrieve",
        "abstain": False,
        "results": [
            {
                "doc_id": "d1",
                "chunk_id": "c1",
                "title": title,
                "text": "Opłata wynosi 5 PLN.",
                "score": 0.4,
                "page": 2,
                "source": {"label": label},
            }
        ],
    }


def _search(body: dict[str, Any]) -> Any:
    async def run() -> Any:
        async with httpx.AsyncClient(
            base_url="https://ragger.invalid",
            transport=httpx.MockTransport(lambda _r: httpx.Response(200, json=body)),
        ) as http:
            return await HttpRaggerClient(http, timeout_s=0.5).search(
                "oplata", groups=list(KNOWLEDGE_GROUPS), top_k=3, trace_id="x"
            )

    return asyncio.run(run())


def test_search_hit_shows_ragger_title_unchanged() -> None:
    hit = _search(_body("Regulamin kart kredytowych", "Regulamin kart kredytowych, s. 2")).hits[0]
    assert hit.title == "Regulamin kart kredytowych"


def test_search_hit_humanizes_slug_title_from_older_ragger() -> None:
    hit = _search(_body("karta-kredytowa--regulamin_wydawania.pdf", "x, s. 2")).hits[0]
    assert hit.title == "Karta kredytowa — regulamin wydawania"
    assert "-" not in hit.title and ".pdf" not in hit.title


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Cennik opłat 2026", "Cennik opłat 2026"),  # tytuł ze spacjami bez zmian
        ("cennik.pdf", "cennik.pdf"),  # bez separatorów nie zgadujemy
        ("cennik-oplat.docx", "Cennik oplat"),
        ("---", "---"),  # brak słów: nie zwracaj pustego
    ],
)
def test_humanize_title(raw: str, expected: str) -> None:
    assert humanize_title(raw) == expected


def test_list_item_carries_title_and_dates() -> None:
    row = {
        "ingest_status": "completed",
        "document": {
            "doc_id": "d1",
            "filename": "cennik-oplat.pdf",
            "title": "Cennik opłat",
            "group_ids": ["simplybot"],
            "created_at": "2026-12-01T10:00:00Z",
            "updated_at": "2026-12-05T10:00:00Z",
        },
    }
    item = _map_list_item(row, "simplybot")
    assert item is not None
    body = item_payload(item)
    assert body["title"] == "Cennik opłat"
    assert body["created_at"] == "2026-12-01T10:00:00Z"
    assert body["updated_at"] == "2026-12-05T10:00:00Z"


def test_list_item_without_title_or_dates_falls_back() -> None:
    row = {"document": {"doc_id": "d1", "filename": "cennik-oplat.pdf", "group_ids": ["simplybot"]}}
    item = _map_list_item(row, "simplybot")
    assert item is not None
    body = item_payload(item)
    assert body["title"] == "Cennik oplat"
    assert body["created_at"] is None and body["updated_at"] is None


def test_fake_upload_has_dates_and_readable_title() -> None:
    async def run() -> Any:
        fake = FakeGroupDocuments()
        return await fake.upload(
            filename="moj-plik.pdf", content=b"%PDF-1.4", content_type="application/pdf"
        )

    (item,) = asyncio.run(run())
    assert item.title == "Moj plik"
    assert item.created_at and item.updated_at
