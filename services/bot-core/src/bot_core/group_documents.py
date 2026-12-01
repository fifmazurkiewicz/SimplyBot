"""F1: dokumenty grupy ``simplybot`` — proxy upload/list/job → Ragger albo fake lokalny."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

from bot_core.ragger_upload import TARGET_GROUP, upload_pdf

logger = logging.getLogger(__name__)

GROUP_ID = TARGET_GROUP  # D-62: ta sama grupa, którą przeszukuje czat
MAX_PDF_BYTES = 25 * 1024 * 1024


@dataclass(frozen=True)
class GroupDocumentItem:
    doc_id: str
    filename: str
    title: str
    status: str
    job_id: str | None = None
    version: int | None = None


@dataclass(frozen=True)
class GroupDocumentJob:
    job_id: str
    doc_id: str
    status: str
    chunks_count: int = 0
    error_code: str | None = None


class GroupDocumentsError(Exception):
    def __init__(self, code: str, *, status_code: int = 502) -> None:
        super().__init__(code)
        self.code = code
        self.status_code = status_code


class GroupDocumentsClient(Protocol):
    async def upload(
        self, *, filename: str, content: bytes, content_type: str | None
    ) -> list[GroupDocumentItem]: ...

    async def list_documents(self) -> list[GroupDocumentItem]: ...

    async def job_status(self, job_id: str) -> GroupDocumentJob: ...


def _require_pdf(filename: str, content: bytes, content_type: str | None) -> None:
    name = filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1].strip() or "upload.pdf"
    if not name.lower().endswith(".pdf"):
        raise GroupDocumentsError("not_pdf", status_code=422)
    if (
        content_type
        and "pdf" not in content_type.lower()
        and content_type != "application/octet-stream"
    ):
        raise GroupDocumentsError("not_pdf", status_code=422)
    if not content.startswith(b"%PDF"):
        raise GroupDocumentsError("not_pdf", status_code=422)
    if len(content) > MAX_PDF_BYTES:
        raise GroupDocumentsError("too_large", status_code=413)


@dataclass
class FakeGroupDocuments:
    """Lokalny stub bez Raggera — CI i ``knowledge_client=fake``."""

    _items: list[GroupDocumentItem] = field(default_factory=list)
    _jobs: dict[str, GroupDocumentJob] = field(default_factory=dict)

    async def upload(
        self, *, filename: str, content: bytes, content_type: str | None
    ) -> list[GroupDocumentItem]:
        _require_pdf(filename, content, content_type)
        name = filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1].strip() or "upload.pdf"
        doc_id = uuid.uuid4().hex
        job_id = uuid.uuid4().hex
        item = GroupDocumentItem(
            doc_id=doc_id,
            filename=name,
            title=name,
            status="queued",
            job_id=job_id,
            version=1,
        )
        self._items.insert(0, item)
        self._jobs[job_id] = GroupDocumentJob(
            job_id=job_id, doc_id=doc_id, status="queued", chunks_count=0
        )
        return [item]

    async def list_documents(self) -> list[GroupDocumentItem]:
        return list(self._items)

    async def job_status(self, job_id: str) -> GroupDocumentJob:
        job = self._jobs.get(job_id)
        if job is None:
            raise GroupDocumentsError("job_not_found", status_code=404)
        if job.status == "queued":
            done = GroupDocumentJob(
                job_id=job.job_id,
                doc_id=job.doc_id,
                status="completed",
                chunks_count=1,
            )
            self._jobs[job_id] = done
            self._items = [
                GroupDocumentItem(
                    doc_id=i.doc_id,
                    filename=i.filename,
                    title=i.title,
                    status="completed" if i.job_id == job_id else i.status,
                    job_id=i.job_id,
                    version=i.version,
                )
                for i in self._items
            ]
            return done
        return job


class HttpGroupDocuments:
    """Proxy Ragger ``POST/GET /v1/documents`` + ``GET /v1/jobs/{id}`` (grupa simplybot).

    ``http`` (klucz read czatu) służy do listy, jobów i weryfikacji grupy; upload idzie
    przez ``upload_http`` (klucz write, ``RAGGER_UPLOAD_API_KEY``), domyślnie ``http``.
    """

    def __init__(
        self,
        http: httpx.AsyncClient,
        *,
        upload_http: httpx.AsyncClient | None = None,
        timeout_s: float = 30.0,
    ) -> None:
        self._http = http
        self._upload_http = upload_http or http
        self._timeout_s = timeout_s

    async def upload(
        self, *, filename: str, content: bytes, content_type: str | None
    ) -> list[GroupDocumentItem]:
        _require_pdf(filename, content, content_type)
        name = filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1].strip() or "upload.pdf"
        try:
            response = await upload_pdf(self._upload_http, name, content)
        except httpx.HTTPError as exc:
            raise GroupDocumentsError("ragger_unavailable", status_code=502) from exc
        if response.status_code in (401, 403):
            # Brak scope write albo target_forbidden (klucz spoza grupy simplybot).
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
                await self._verify_group(item.doc_id)
        return items

    async def _verify_group(self, doc_id: str) -> None:
        """Ragger sprzed F1 ignoruje ``target`` i bierze grupy klucza: sprawdzamy wynik.

        Dokument poza simplybot (albo niewidoczny dla klucza czatu → 404) to błąd
        ``wrong_group``; brak możliwości sprawdzenia tylko logujemy.
        """
        try:
            uuid.UUID(doc_id)
        except ValueError as exc:  # trafia do ścieżki — nie ufamy surowemu stringowi
            raise GroupDocumentsError("ragger_unavailable", status_code=502) from exc
        try:
            response = await self._http.get(
                f"/v1/documents/{doc_id}", timeout=self._timeout_s, follow_redirects=False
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
        if GROUP_ID not in groups:
            logger.warning("ragger upload outside target group", extra={"stage": "ragger_upload"})
            raise GroupDocumentsError("wrong_group", status_code=502)

    async def list_documents(self) -> list[GroupDocumentItem]:
        try:
            response = await self._http.get(
                "/v1/documents",
                timeout=self._timeout_s,
                follow_redirects=False,
            )
        except httpx.HTTPError as exc:
            raise GroupDocumentsError("ragger_unavailable", status_code=502) from exc
        if response.status_code in (401, 403):
            raise GroupDocumentsError("forbidden", status_code=403)
        if response.status_code >= 400:
            raise GroupDocumentsError("ragger_unavailable", status_code=502)
        body = response.json()
        if not isinstance(body, dict):
            raise GroupDocumentsError("ragger_unavailable", status_code=502)
        out: list[GroupDocumentItem] = []
        for row in body.get("items") or []:
            mapped = _map_list_item(row)
            if mapped is not None:
                out.append(mapped)
        return out

    async def job_status(self, job_id: str) -> GroupDocumentJob:
        try:
            response = await self._http.get(
                f"/v1/jobs/{job_id}",
                timeout=self._timeout_s,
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
        body = response.json()
        if not isinstance(body, dict):
            raise GroupDocumentsError("ragger_unavailable", status_code=502)
        return GroupDocumentJob(
            job_id=str(body.get("job_id") or job_id),
            doc_id=str(body.get("doc_id") or ""),
            status=str(body.get("status") or "unknown"),
            chunks_count=int(body.get("chunks_count") or 0),
            error_code=str(body["error_code"]) if body.get("error_code") else None,
        )


def _map_upload_item(row: Any) -> GroupDocumentItem:
    if not isinstance(row, dict):
        raise GroupDocumentsError("ragger_unavailable", status_code=502)
    filename = str(row.get("filename") or "upload.pdf")
    status = str(row.get("status") or "queued")
    doc_id = str(row.get("doc_id") or "")
    job_raw = row.get("job_id")
    version = row.get("version")
    return GroupDocumentItem(
        doc_id=doc_id,
        filename=filename,
        title=filename,
        status=status,
        job_id=str(job_raw) if job_raw else None,
        version=int(version) if isinstance(version, int) else None,
    )


def _map_list_item(row: Any) -> GroupDocumentItem | None:
    if not isinstance(row, dict):
        return None
    doc = row.get("document")
    if not isinstance(doc, dict):
        return None
    groups = doc.get("group_ids") or []
    if isinstance(groups, list) and groups and GROUP_ID not in groups:
        return None
    filename = str(doc.get("filename") or "document.pdf")
    title = str(doc.get("title") or filename)
    job_raw = row.get("job_id")
    version = row.get("version")
    return GroupDocumentItem(
        doc_id=str(doc.get("doc_id") or ""),
        filename=filename,
        title=title,
        status=str(row.get("ingest_status") or "unknown"),
        job_id=str(job_raw) if job_raw else None,
        version=int(version) if isinstance(version, int) else None,
    )


def item_payload(item: GroupDocumentItem) -> dict[str, Any]:
    body: dict[str, Any] = {
        "doc_id": item.doc_id,
        "filename": item.filename,
        "title": item.title,
        "status": item.status,
        "job_id": item.job_id,
    }
    if item.version is not None:
        body["version"] = item.version
    return body


def job_payload(job: GroupDocumentJob) -> dict[str, Any]:
    return {
        "job_id": job.job_id,
        "doc_id": job.doc_id,
        "status": job.status,
        "chunks_count": job.chunks_count,
        "error_code": job.error_code,
    }
