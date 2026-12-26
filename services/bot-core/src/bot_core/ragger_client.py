"""Jedyna granica HTTP bot-core → Ragger.

Klient implementuje port wiedzy i port dokumentów. Konsumenci pozostają zależni od
ich małych protokołów, natomiast szczegóły transportu, walidacji odpowiedzi i
mapowania błędów są skupione tutaj. Miejsca oznaczone kontraktami RG można później
podmienić bez zmian w przebiegu rozmowy ani routerach admina.
"""

from __future__ import annotations

import logging
import re
import uuid
from collections.abc import AsyncIterator, Mapping
from typing import Any, Literal, Protocol
from urllib.parse import quote

import httpx
import logbuffer
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from bot_core.analyze_reindex import AnalyzeReindexClient
from bot_core.group_documents import (
    DOCX_MIME,
    GROUP_ID,
    DocumentChunk,
    DocumentChunkPage,
    GroupDocumentItem,
    GroupDocumentJob,
    GroupDocumentsClient,
    GroupDocumentsError,
    _base_name,
    _map_list_item,
    _map_upload_item,
    upload_kind,
)
from bot_core.knowledge import (
    DECISION_THRESHOLD,
    SEARCH_PATH,
    Hit,
    KnowledgeClient,
    SearchResult,
    humanize_title,
)
from bot_core.persona.masking import redact_for_search

logger = logging.getLogger(__name__)

UPLOAD_TIMEOUT_S = 60.0
ANALYZE_TIMEOUT_S = 60.0  # publikacja robi snapshot kolekcji; SSE ma keepalive co ~15 s
_ERROR_CODE = re.compile(r"[a-z0-9_]{1,64}")


async def _add_correlation(request: httpx.Request) -> None:
    """Identyfikatory przy każdym wywołaniu Raggera: korelacja logów i sesji w Langfuse."""
    request.headers.update(logbuffer.correlation_headers())
    context = logbuffer.current()
    if conversation_id := context.get("conversation_id"):
        request.headers["X-Session-Id"] = conversation_id
    if user_id := context.get("user_id"):
        request.headers["X-User-Id"] = user_id


class RaggerClient(KnowledgeClient, GroupDocumentsClient, AnalyzeReindexClient, Protocol):
    """Pełny, typowany port wszystkich operacji SimplyBot → Ragger."""


def _ragger_error_code(response: httpx.Response) -> str | None:
    try:
        body = response.json()
    except ValueError:
        return None
    error = body.get("error") if isinstance(body, dict) else None
    # RG-ERROR-CONTRACT: ``{"error": "<kod>", "detail": "<opis>"}``; starsze formy niżej.
    code = (error.get("code") if isinstance(error, dict) else error) or (
        body.get("detail") if isinstance(body, dict) else None
    )
    return code if isinstance(code, str) else None


def _rate_limited(response: httpx.Response) -> GroupDocumentsError:
    """429 z Raggera → 429 do UI z ``Retry-After`` (sekundy, 1–120; domyślnie 5)."""
    try:
        wait = int(response.headers.get("retry-after", ""))
    except ValueError:
        wait = 5
    return GroupDocumentsError("rate_limited", status_code=429, retry_after=min(max(wait, 1), 120))


class _Source(BaseModel):
    """Display metadata from the finalized RG-CITATION-SCHEMA contract."""

    model_config = ConfigDict(strict=True)
    label: str = Field(min_length=1)  # tylko do wyświetlania, nie parsować
    url: str | None = None


def safe_http_url(value: object) -> str | None:
    """URL źródła do linku w UI: tylko http(s), bez białych znaków; inaczej brak linku."""
    if not isinstance(value, str):
        return None
    url = value.strip()
    if len(url) > 2048 or any(ch.isspace() for ch in url):
        return None
    return url if url.lower().startswith(("https://", "http://")) else None


class _DecisionScore(BaseModel):
    model_config = ConfigDict(strict=True)
    p_yes: float


class _Stages(BaseModel):
    model_config = ConfigDict(strict=True)
    gemini_decisions: _DecisionScore | None = None


class _Fragment(BaseModel):
    model_config = ConfigDict(strict=True)
    doc_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    text: str = Field(min_length=1)
    score: float = Field(allow_inf_nan=False)
    source: _Source
    # RG-CITATION-SCHEMA: pola cytatu opcjonalne po naszej stronie (zgodność wstecz ze starszym
    # Raggerem); `content_hash`, jeśli jest, musi mieć kontraktowy format.
    chunk_id: str | None = Field(default=None, min_length=1)
    page: int | None = Field(default=None, ge=1)
    page_end: int | None = Field(default=None, ge=1)
    section: str | None = None
    content_hash: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    # Manifest banku (Ragger rg-manifest-titles): adres strony źródłowej; opcjonalny.
    source_url: str | None = None
    stages: _Stages | None = None


class _SearchResponse(BaseModel):
    model_config = ConfigDict(strict=True)
    trace_id: str = Field(min_length=1)
    query_class: Literal["retrieve", "decompose", "clarify", "refuse"]
    abstain: bool
    results: list[_Fragment] = Field(max_length=30)


async def upload_pdf(
    http: httpx.AsyncClient,
    filename: str,
    pdf: bytes,
    content_type: str = "application/pdf",
    group_id: str = GROUP_ID,
) -> httpx.Response:
    """Niskopoziomowy request uploadu; publiczny klient mapuje jego wynik."""

    return await http.post(
        "/v1/documents",
        files={"files[]": (filename, pdf, content_type)},
        data={"target": f"group:{group_id}"},
        timeout=UPLOAD_TIMEOUT_S,
        follow_redirects=False,
    )


def _map_chunk(row: object) -> DocumentChunk | None:
    if not isinstance(row, dict) or not isinstance(text := row.get("text"), str) or not text:
        return None
    page, page_end, section = row.get("page"), row.get("page_end"), row.get("section")
    return DocumentChunk(
        chunk_id=str(row.get("chunk_id") or ""),
        text=text,
        kind="table" if row.get("kind") == "table" else "text",
        page=page if isinstance(page, int) else None,
        page_end=page_end if isinstance(page_end, int) else None,
        section=section if isinstance(section, str) and section else None,
    )


class HttpRaggerClient:
    """Jeden adapter HTTP dla wyszukiwania i zarządzania dokumentami Raggera."""

    def __init__(
        self,
        http: httpx.AsyncClient,
        *,
        upload_http: httpx.AsyncClient | None = None,
        search_timeout_s: float = 15.0,
        documents_timeout_s: float = 30.0,
        timeout_s: float | None = None,
    ) -> None:
        # ``timeout_s`` zachowuje kompatybilność konstruktorów dawnych adapterów.
        if timeout_s is not None:
            search_timeout_s = timeout_s
            documents_timeout_s = timeout_s
        self._http = http
        self._upload_http = upload_http or http
        for client in {self._http, self._upload_http}:
            client.event_hooks = {"request": [_add_correlation]}
        self._search_timeout_s = search_timeout_s
        self._documents_timeout_s = documents_timeout_s

    async def search(
        self, query: str, *, groups: list[str], top_k: int, trace_id: str
    ) -> SearchResult:
        query = redact_for_search(query).strip()
        if not query or len(query) > 2000 or not groups or not all(groups) or not 1 <= top_k <= 30:
            return SearchResult(status="unavailable", error="invalid_request")
        try:
            response = await self._http.post(
                SEARCH_PATH,
                json={
                    "query": query,
                    "scope": {"group_ids": groups},
                    "top_k": top_k,
                    "pipeline": {"decision_threshold": DECISION_THRESHOLD},
                },
                headers={"Accept": "application/json"},
                timeout=self._search_timeout_s,
                follow_redirects=False,
            )
            if response.status_code == 401:
                return SearchResult(status="unavailable", error="http_401")
            if response.status_code == 403:
                return SearchResult(status="unavailable", error="http_403")
            if response.status_code >= 500:
                return SearchResult(status="unavailable", error="http_5xx")
            response.raise_for_status()
            body = response.json()
            if not isinstance(body, dict):
                return SearchResult(status="unavailable")
            result = _SearchResponse.model_validate(body)
        except httpx.TimeoutException:
            return SearchResult(status="unavailable", error="timeout")
        except (httpx.HTTPError, ValidationError, ValueError):
            # RG-ERROR-CONTRACT seam: map provider codes here when its schema lands.
            return SearchResult(status="unavailable", error="provider_response")
        if result.abstain or result.query_class in ("clarify", "refuse") or not result.results:
            return SearchResult(
                status="no_evidence", ragger_trace_id=result.trace_id, raw_response=body
            )
        return SearchResult(
            status="ok",
            ragger_trace_id=result.trace_id,
            hits=[
                Hit(
                    row.doc_id,
                    humanize_title(row.title),
                    row.text,
                    row.source.label,
                    row.score,
                    chunk_id=row.chunk_id,
                    page=row.page,
                    page_end=row.page_end,
                    section=row.section,
                    content_hash=row.content_hash,
                    url=safe_http_url(row.source_url) or safe_http_url(row.source.url),
                    p_yes=row.stages.gemini_decisions.p_yes
                    if row.stages and row.stages.gemini_decisions
                    else None,
                )
                for row in result.results[:top_k]
            ],
            raw_response=body,
        )

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, str],
        body: dict[str, Any] | None,
    ) -> tuple[int, Any]:
        """D-148: port ``AnalyzeReindexClient`` — odpowiedź Raggera bez przekształceń."""
        try:
            response = await self._http.request(
                method,
                path,
                params=dict(params),
                json=body,
                timeout=ANALYZE_TIMEOUT_S,
                follow_redirects=False,
            )
        except httpx.HTTPError as exc:
            raise GroupDocumentsError("ragger_unavailable", status_code=502) from exc
        self._check_analyze_status(response)
        try:
            return response.status_code, response.json()
        except ValueError as exc:
            raise GroupDocumentsError("ragger_unavailable", status_code=502) from exc

    async def stream(
        self, path: str, *, params: Mapping[str, str], last_event_id: str | None
    ) -> AsyncIterator[bytes]:
        request = self._http.build_request(
            "GET",
            path,
            params=dict(params),
            headers={"Accept": "text/event-stream"}
            | ({"Last-Event-ID": last_event_id} if last_event_id else {}),
            timeout=ANALYZE_TIMEOUT_S,
        )
        try:
            response = await self._http.send(request, stream=True)
            if response.status_code != 200:
                await response.aread()
        except httpx.HTTPError as exc:
            raise GroupDocumentsError("ragger_unavailable", status_code=502) from exc
        if response.status_code != 200:
            await response.aclose()
            self._check_analyze_status(response)
            raise GroupDocumentsError("ragger_unavailable", status_code=502)

        async def chunks() -> AsyncIterator[bytes]:
            try:
                async for chunk in response.aiter_bytes():
                    yield chunk
            except httpx.HTTPError:
                # Klient UI wznawia od ostatniego `seq`; zerwanie nie jest błędem tury.
                logger.warning("ragger events interrupted", extra={"stage": "analyze_reindex"})
            finally:
                await response.aclose()

        return chunks()

    @staticmethod
    def _check_analyze_status(response: httpx.Response) -> None:
        status = response.status_code
        if status < 300:
            return
        # 401 to problem klucza bot-core, nie sesji użytkownika: nie może go wylogować.
        if status == 401 or status >= 500 or status < 400:
            raise GroupDocumentsError("ragger_unavailable", status_code=502)
        if status == 429:
            raise _rate_limited(response)
        code = _ragger_error_code(response)
        if code is None or not _ERROR_CODE.fullmatch(code):
            code = "analyze_reindex_failed"
        raise GroupDocumentsError(code, status_code=status)  # type: ignore[arg-type]

    async def create_group(self, *, slug: str, name: str) -> None:
        """Ragger PR #274: ``POST /v1/groups`` kluczem ze scope ``groups`` (grupa → klucz)."""
        response = await self._group_call("POST", "/v1/groups", json={"slug": slug, "name": name})
        if response.status_code == 409:
            code = _ragger_error_code(response)
            raise GroupDocumentsError(
                "group_limit_exceeded" if code == "group_limit_exceeded" else "group_exists",
                status_code=409,
            )
        self._check_group_status(response)

    async def delete_group(self, group_id: str) -> None:
        """``DELETE /v1/groups/{id}`` — Ragger kasuje dokumenty i chunki grupy kaskadowo."""
        response = await self._group_call("DELETE", f"/v1/groups/{quote(group_id, safe='')}")
        if response.status_code == 404:
            return  # po stronie Raggera już jej nie ma; rejestr lokalny wolno domknąć
        self._check_group_status(response)

    async def _group_call(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        try:
            return await self._http.request(
                method,
                path,
                timeout=self._documents_timeout_s,
                follow_redirects=False,
                **kwargs,
            )
        except httpx.HTTPError as exc:
            raise GroupDocumentsError("ragger_unavailable", status_code=502) from exc

    @staticmethod
    def _check_group_status(response: httpx.Response) -> None:
        if response.status_code in (401, 403):
            raise GroupDocumentsError("forbidden", status_code=403)
        if response.status_code >= 500:
            raise GroupDocumentsError("ragger_unavailable", status_code=502)
        if response.status_code >= 400:
            raise GroupDocumentsError("upload_rejected", status_code=422)

    async def upload(
        self,
        *,
        filename: str,
        content: bytes,
        content_type: str | None,
        group_id: str = GROUP_ID,
    ) -> list[GroupDocumentItem]:
        kind = upload_kind(filename, content, content_type)
        name = _base_name(filename)
        mime = DOCX_MIME if kind == "docx" else "application/pdf"
        try:
            response = await upload_pdf(self._upload_http, name, content, mime, group_id)
        except httpx.HTTPError as exc:
            raise GroupDocumentsError("ragger_unavailable", status_code=502) from exc
        if response.status_code in (401, 403):
            logger.warning("ragger upload forbidden", extra={"stage": "ragger_upload"})
            raise GroupDocumentsError("forbidden", status_code=403)
        if response.status_code >= 500:
            raise GroupDocumentsError("ragger_unavailable", status_code=502)
        if response.status_code >= 400:
            raise GroupDocumentsError("upload_rejected", status_code=422)
        try:
            body = response.json()
        except ValueError as exc:
            raise GroupDocumentsError("ragger_unavailable", status_code=502) from exc
        if not isinstance(body, dict):
            raise GroupDocumentsError("ragger_unavailable", status_code=502)
        items = [_map_upload_item(row) for row in body.get("items") or []]
        for item in items:
            if item.status in ("queued", "unchanged"):
                await self._verify_group(item.doc_id, group_id)
        return items

    async def _verify_group(self, doc_id: str, group_id: str) -> None:
        try:
            uuid.UUID(doc_id)
        except ValueError as exc:
            raise GroupDocumentsError("ragger_unavailable", status_code=502) from exc
        try:
            response = await self._http.get(
                f"/v1/documents/{doc_id}",
                timeout=self._documents_timeout_s,
                follow_redirects=False,
            )
            if response.status_code == 404:
                groups: Any = []
            else:
                response.raise_for_status()
                doc = response.json().get("document")
                groups = doc.get("group_ids") if isinstance(doc, dict) else None
        except (httpx.HTTPError, ValueError, AttributeError):
            logger.warning("ragger upload group unverified", extra={"stage": "ragger_upload"})
            return
        if not isinstance(groups, list):
            logger.warning("ragger upload group unverified", extra={"stage": "ragger_upload"})
            return
        if group_id not in groups:
            logger.warning("ragger upload outside target group", extra={"stage": "ragger_upload"})
            raise GroupDocumentsError("wrong_group", status_code=502)

    async def list_documents(self, group_id: str = GROUP_ID) -> list[GroupDocumentItem]:
        try:
            response = await self._http.get(
                "/v1/documents",
                timeout=self._documents_timeout_s,
                follow_redirects=False,
            )
        except httpx.HTTPError as exc:
            raise GroupDocumentsError("ragger_unavailable", status_code=502) from exc
        if response.status_code in (401, 403):
            raise GroupDocumentsError("forbidden", status_code=403)
        if response.status_code == 429:
            raise _rate_limited(response)
        if response.status_code >= 400:
            raise GroupDocumentsError("ragger_unavailable", status_code=502)
        try:
            body = response.json()
        except ValueError as exc:
            raise GroupDocumentsError("ragger_unavailable", status_code=502) from exc
        if not isinstance(body, dict):
            raise GroupDocumentsError("ragger_unavailable", status_code=502)
        return [
            mapped for row in body.get("items") or [] if (mapped := _map_list_item(row, group_id))
        ]

    async def job_status(self, job_id: str) -> GroupDocumentJob:
        try:
            response = await self._http.get(
                f"/v1/jobs/{job_id}",
                timeout=self._documents_timeout_s,
                follow_redirects=False,
            )
        except httpx.HTTPError as exc:
            raise GroupDocumentsError("ragger_unavailable", status_code=502) from exc
        if response.status_code == 404:
            raise GroupDocumentsError("job_not_found", status_code=404)
        if response.status_code in (401, 403):
            raise GroupDocumentsError("forbidden", status_code=403)
        if response.status_code >= 400:
            raise GroupDocumentsError("ragger_unavailable", status_code=502)
        try:
            body = response.json()
        except ValueError as exc:
            raise GroupDocumentsError("ragger_unavailable", status_code=502) from exc
        if not isinstance(body, dict):
            raise GroupDocumentsError("ragger_unavailable", status_code=502)
        return GroupDocumentJob(
            job_id=str(body.get("job_id") or job_id),
            doc_id=str(body.get("doc_id") or ""),
            status=str(body.get("status") or "unknown"),
            chunks_count=int(body.get("chunks_count") or 0),
            error_code=str(body["error_code"]) if body.get("error_code") else None,
        )

    async def document_group_ids(self, doc_id: str) -> list[str]:
        body = await self._document_get(f"/v1/documents/{quote(doc_id, safe='')}")
        doc = body.get("document")
        groups = doc.get("group_ids") if isinstance(doc, dict) else None
        if not isinstance(groups, list):
            raise GroupDocumentsError("ragger_unavailable", status_code=502)
        return [str(group) for group in groups]

    async def document_chunks(self, doc_id: str, *, offset: int, limit: int) -> DocumentChunkPage:
        body = await self._document_get(
            f"/v1/documents/{quote(doc_id, safe='')}/chunks",
            params={"offset": offset, "limit": limit},
        )
        rows, next_offset = body.get("items"), body.get("next_offset")
        if not isinstance(rows, list):
            raise GroupDocumentsError("ragger_unavailable", status_code=502)
        return DocumentChunkPage(
            [chunk for row in rows if (chunk := _map_chunk(row))],
            next_offset if isinstance(next_offset, int) else None,
        )

    async def detach_document(self, doc_id: str, group_id: str) -> list[str]:
        """``DELETE /v1/documents/{id}/groups/{group}``: tylko ta grupa; zwraca pozostałe."""
        path = f"/v1/documents/{quote(doc_id, safe='')}/groups/{quote(group_id, safe='')}"
        response = await self._group_call("DELETE", path)
        status = response.status_code
        if status == 200:
            try:
                groups = response.json().get("group_ids")
            except (ValueError, AttributeError):
                groups = None
            if not isinstance(groups, list):
                raise GroupDocumentsError("ragger_unavailable", status_code=502)
            return [str(group) for group in groups]
        if status in (401, 403):
            raise GroupDocumentsError("forbidden", status_code=403)
        if status == 404:
            raise GroupDocumentsError("document_not_found", status_code=404)
        if status == 409:
            raise GroupDocumentsError("last_group", status_code=409)
        if status == 429:
            raise _rate_limited(response)
        raise GroupDocumentsError("ragger_unavailable", status_code=502)

    async def trash_document(self, doc_id: str) -> None:
        """``DELETE /v1/documents/{id}`` bez ``purge``: dokument trafia do kosza Raggera."""
        response = await self._group_call("DELETE", f"/v1/documents/{quote(doc_id, safe='')}")
        status = response.status_code
        if status == 200:
            return
        if status in (401, 403):
            raise GroupDocumentsError("forbidden", status_code=403)
        if status == 404:
            raise GroupDocumentsError("document_not_found", status_code=404)
        if status == 409:
            raise GroupDocumentsError("document_in_trash", status_code=409)
        if status == 429:
            raise _rate_limited(response)
        raise GroupDocumentsError("ragger_unavailable", status_code=502)

    async def _document_get(self, path: str, **kwargs: Any) -> dict[str, Any]:
        response = await self._group_call("GET", path, **kwargs)
        status = response.status_code
        if status in (401, 403):
            raise GroupDocumentsError("forbidden", status_code=403)
        if status == 404:
            raise GroupDocumentsError("document_not_found", status_code=404)
        if status == 429:
            raise _rate_limited(response)
        if status == 409:
            trashed = _ragger_error_code(response) == "document_in_trash"
            raise GroupDocumentsError(
                "document_in_trash" if trashed else "document_not_ready", status_code=409
            )
        if status == 503 and _ragger_error_code(response) == "index_unavailable":
            raise GroupDocumentsError("index_unavailable", status_code=503)
        if status != 200:
            raise GroupDocumentsError("ragger_unavailable", status_code=502)
        try:
            body = response.json()
        except ValueError as exc:
            raise GroupDocumentsError("ragger_unavailable", status_code=502) from exc
        if not isinstance(body, dict):
            raise GroupDocumentsError("ragger_unavailable", status_code=502)
        return body


# Tymczasowe nazwy kompatybilności; implementacja transportu jest jedna.
HttpKnowledgeClient = HttpRaggerClient
HttpGroupDocuments = HttpRaggerClient
