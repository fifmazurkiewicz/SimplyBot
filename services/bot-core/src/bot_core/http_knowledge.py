"""HttpKnowledgeClient: bot-core → Ragger ``POST /v1/search`` (JSON).

Caller owns ``httpx.AsyncClient`` (base URL + Bearer / optional ``X-API-Key``).
Adapter does not load credentials, retry, or fall back to fake evidence.
"""

from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from bot_core.knowledge import Hit, SearchResult
from bot_core.persona.masking import redact_for_search


class _Source(BaseModel):
    model_config = ConfigDict(strict=True)
    label: str = Field(min_length=1)


class _Fragment(BaseModel):
    model_config = ConfigDict(strict=True)
    doc_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    text: str = Field(min_length=1)
    score: float = Field(allow_inf_nan=False)
    source: _Source


class _SearchResponse(BaseModel):
    model_config = ConfigDict(strict=True)
    trace_id: str = Field(min_length=1)
    query_class: Literal["retrieve", "decompose", "clarify", "refuse"]
    abstain: bool
    results: list[_Fragment] = Field(max_length=30)


class HttpKnowledgeClient:
    """KnowledgeClient over one bounded JSON request; runtime activation is deferred."""

    def __init__(self, http: httpx.AsyncClient, *, timeout_s: float = 15.0) -> None:
        self._http = http
        self._timeout_s = timeout_s

    async def search(
        self, query: str, *, groups: list[str], top_k: int, trace_id: str
    ) -> SearchResult:
        query = redact_for_search(query).strip()
        if not query or len(query) > 2000 or not groups or not all(groups) or not 1 <= top_k <= 30:
            return SearchResult(status="unavailable", error="invalid_request")
        try:
            response = await self._http.post(
                "/v1/search",
                json={"query": query, "scope": {"group_ids": groups}, "top_k": top_k},
                headers={"Accept": "application/json"},
                timeout=self._timeout_s,
                follow_redirects=False,
            )
            response.raise_for_status()
            body = response.json()
            if not isinstance(body, dict):
                return SearchResult(status="unavailable")
            result = _SearchResponse.model_validate(body)
        except (httpx.HTTPError, ValidationError, ValueError):
            # Neither provider response bodies nor request/exception text are logged.
            return SearchResult(status="unavailable", error="provider_response")
        if result.abstain or result.query_class in ("clarify", "refuse") or not result.results:
            return SearchResult(
                status="no_evidence",
                ragger_trace_id=result.trace_id,
                raw_response=body,
            )
        return SearchResult(
            status="ok",
            ragger_trace_id=result.trace_id,
            hits=[
                Hit(row.doc_id, row.title, row.text, row.source.label, row.score)
                for row in result.results[:top_k]
            ],
            raw_response=body,
        )
