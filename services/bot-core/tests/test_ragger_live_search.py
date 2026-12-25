"""Live smoke: HttpKnowledgeClient → Ragger ``POST /v1/simplybot/search`` (nie Fake).

Wymagane env (tylko lokalnie / owner; CI bez nich → skip):
- ``RAGGER_BASE_URL`` (alias ``RAGGER_URL``) — baza Raggera, np. ``http://127.0.0.1:8010``
- ``RAGGER_API_KEY`` — klucz aplikacji SimplyBot z dostępem do grupy ``simplybot``

Seed w repo Raggera (``backend/``)::

    uv run ragger-admin group create simplybot
    uv run ragger-admin key create --app simplybot --group simplybot --scope read

Potem wgraj PDF do grupy ``simplybot`` (indeks/BGE). Pełna checklista:
``docs/demo-ragger.md``. Offline MockTransport: ``test_http_knowledge.py``,
``test_ragger_wiring.py``, ``test_rag04_contract.py``.
"""

from __future__ import annotations

import asyncio
import os
from typing import Any

import httpx
import pytest
from bot_core.http_knowledge import HttpKnowledgeClient
from bot_core.turns import KNOWLEDGE_GROUPS

_BASE = (os.environ.get("RAGGER_BASE_URL") or os.environ.get("RAGGER_URL") or "").strip()
_KEY = (os.environ.get("RAGGER_API_KEY") or "").strip()
_LIVE = bool(_BASE and _KEY)

pytestmark = [
    pytest.mark.live_network,
    pytest.mark.skipif(
        not _LIVE,
        reason=(
            "live Ragger: ustaw RAGGER_BASE_URL (lub RAGGER_URL) + RAGGER_API_KEY "
            "(klucz simplybot); zob. docs/development.md i docs/demo-ragger.md"
        ),
    ),
]


def _assert_rrf_stages(fragment: dict[str, Any]) -> None:
    stages = fragment.get("stages")
    assert isinstance(stages, dict), f"fragment missing stages: {fragment.keys()}"
    for name in ("bm25", "knn", "rrf"):
        assert name in stages, f"stages missing {name}: {sorted(stages)}"


async def _live_search() -> tuple[dict[str, Any], Any]:
    async with httpx.AsyncClient(
        base_url=_BASE.rstrip("/"),
        headers={
            "Authorization": f"Bearer {_KEY}",
            "X-API-Key": _KEY,
            "Accept": "application/json",
        },
        timeout=10.0,
        follow_redirects=False,
    ) as http:
        query = "Jakie są opłaty za rachunek oszczędnościowy?"
        raw = await http.post(
            "/v1/simplybot/search",
            json={
                "query": query,
                "scope": {"group_ids": list(KNOWLEDGE_GROUPS)},
                "top_k": 3,
            },
        )
        raw.raise_for_status()
        body = raw.json()
        assert isinstance(body, dict)
        mapped = await HttpKnowledgeClient(http, timeout_s=10.0).search(
            query,
            groups=list(KNOWLEDGE_GROUPS),
            top_k=3,
            trace_id="live-ragger-smoke",
        )
        return body, mapped


def test_live_ragger_search_returns_fragments_with_rrf_stages() -> None:
    """Żywy indeks: fragmenty ze stages bm25/knn/rrf; klient mapuje na Hit."""
    body, mapped = asyncio.run(_live_search())

    assert body.get("trace_id")
    assert "abstain" in body
    results = body.get("results")
    assert isinstance(results, list)
    assert results, "brak fragmentów — seed grupy simplybot + PDF (BGE/indeks); docs/demo-ragger.md"
    for fragment in results:
        assert isinstance(fragment, dict)
        _assert_rrf_stages(fragment)
        assert fragment.get("source", {}).get("label")

    assert mapped.status == "ok"
    assert mapped.hits
    assert mapped.ragger_trace_id == body["trace_id"]
    assert mapped.hits[0].locator
