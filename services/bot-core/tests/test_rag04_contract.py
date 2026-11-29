"""RAG-04 stub: offline contract bot ↔ Ragger ``POST /v1/search``.

Pins the request/response envelope assumed from Ragger OpenAPI (API-01)
and SimplyBot ADR 0001 §3 / D-62, via ``httpx.MockTransport``. No network,
no golden benchmark, no live Ragger — those stay owner-run outside CI.

When a vendored ``search.openapi.yaml`` lands in-repo, replace the skipped
marker below with schema validation against that artifact.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx
import pytest
from bot_core.http_knowledge import HttpKnowledgeClient
from bot_core.knowledge import Hit
from bot_core.turns import KNOWLEDGE_GROUPS


def _ok_body(**changes: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "trace_id": "ragger-contract-trace",
        "query_class": "retrieve",
        "abstain": False,
        "results": [
            {
                "doc_id": "doc-synth-1",
                "title": "Synthetic fee schedule",
                "text": "Synthetic monthly fee is 5 PLN.",
                "score": 0.42,
                "source": {"label": "Synthetic fee schedule, p. 1"},
            }
        ],
    }
    body.update(changes)
    return body


async def _search(handler: Any, **kwargs: Any) -> Any:
    async with httpx.AsyncClient(
        base_url="https://ragger.contract.invalid",
        transport=httpx.MockTransport(handler),
        follow_redirects=False,
    ) as http:
        return await HttpKnowledgeClient(http, timeout_s=0.5).search(
            kwargs.pop("query", "jaka jest oplata miesieczna"),
            groups=kwargs.pop("groups", list(KNOWLEDGE_GROUPS)),
            top_k=kwargs.pop("top_k", 3),
            trace_id="bot-contract-trace",
        )


def test_rag04_offline_search_envelope_uses_simplybot_group() -> None:
    """CI stub: request shape + simplybot scope + Hit mapping (no network)."""
    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=_ok_body())

    result = asyncio.run(_search(handle))

    assert len(seen) == 1
    request = seen[0]
    assert request.method == "POST"
    assert request.url.path == "/v1/search"
    assert request.headers["accept"] == "application/json"

    payload = json.loads(request.content)
    assert set(payload) == {"query", "scope", "top_k"}
    assert payload["scope"] == {"group_ids": ["simplybot"]}
    assert payload["top_k"] == 3
    assert isinstance(payload["query"], str) and payload["query"].strip()

    assert result.status == "ok"
    assert result.ragger_trace_id == "ragger-contract-trace"
    assert result.hits == [
        Hit(
            "doc-synth-1",
            "Synthetic fee schedule",
            "Synthetic monthly fee is 5 PLN.",
            "Synthetic fee schedule, p. 1",
            0.42,
        )
    ]


def test_rag04_offline_abstain_is_no_evidence() -> None:
    result = asyncio.run(
        _search(lambda _r: httpx.Response(200, json=_ok_body(abstain=True, results=[])))
    )
    assert result.status == "no_evidence"
    assert result.hits == []


@pytest.mark.skip(
    reason=(
        "RAG-04 follow-up: validate against vendored Ragger search.openapi.yaml "
        "in CI once the artifact is checked in; live golden/QA-22 stays owner-run."
    )
)
def test_rag04_openapi_schema_validation_pending() -> None:
    raise AssertionError("unreachable while skipped")
