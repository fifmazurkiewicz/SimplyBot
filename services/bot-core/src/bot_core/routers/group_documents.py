"""Dokumenty grup (proxy → Ragger): lista dla uprawnionych, wgrywanie dla właściciela/admina."""

from __future__ import annotations

import logging
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status

from bot_core.accounts.deps import get_current_account
from bot_core.accounts.store import Account
from bot_core.analyze_reindex import ACTIVE_STATES, AnalyzeReindexClient, scope_path
from bot_core.doc_groups import DEFAULT_GROUP, DocGroupStore
from bot_core.group_documents import (
    GROUP_ID,
    MAX_UPLOAD_BYTES,
    GroupDocumentsClient,
    GroupDocumentsError,
    chunk_page_payload,
    item_payload,
    job_payload,
    upload_kind,
)

router = APIRouter(prefix="/v1/group-documents", tags=["group-documents"])
logger = logging.getLogger(__name__)

_INGEST_PENDING = frozenset({"queued", "parsing", "chunking", "indexing"})


def get_group_documents(request: Request) -> GroupDocumentsClient:
    client: GroupDocumentsClient = request.app.state.group_documents
    return client


def http_error(exc: GroupDocumentsError) -> HTTPException:
    headers = {"Retry-After": str(exc.retry_after)} if exc.retry_after else None
    return HTTPException(status_code=exc.status_code, detail=exc.code, headers=headers)


def _authorize(request: Request, account: Account, group_id: str, *, write: bool) -> None:
    """Brak grupy/dostępu → 404; zapis bez uprawnień → 403. Grupa bazowa: tylko admin."""
    groups: DocGroupStore = request.app.state.doc_groups
    access = groups.access(account, group_id)
    if access is None:
        raise HTTPException(status_code=404, detail="group_not_found")
    if group_id == DEFAULT_GROUP and access != "admin":
        raise HTTPException(status_code=403, detail="forbidden")
    if write and access not in ("admin", "owner"):
        raise HTTPException(status_code=403, detail="forbidden")


def _formats(request: Request) -> list[str]:
    return ["pdf", "docx"] if request.app.state.settings.group_docs_docx_enabled else ["pdf"]


@router.get("")
async def list_group_documents(
    request: Request,
    client: Annotated[GroupDocumentsClient, Depends(get_group_documents)],
    account: Annotated[Account, Depends(get_current_account)],
    group_id: str = GROUP_ID,
) -> dict[str, Any]:
    _authorize(request, account, group_id, write=False)
    try:
        items = await client.list_documents(group_id)
    except GroupDocumentsError as exc:
        raise http_error(exc) from exc
    return {
        "group_id": group_id,
        "documents": [item_payload(item) for item in items],
        "upload": {"formats": _formats(request), "max_bytes": MAX_UPLOAD_BYTES},
    }


@router.post("", status_code=status.HTTP_202_ACCEPTED)
async def upload_group_document(
    request: Request,
    client: Annotated[GroupDocumentsClient, Depends(get_group_documents)],
    account: Annotated[Account, Depends(get_current_account)],
    file: Annotated[UploadFile, File()],
    group_id: str = GROUP_ID,
) -> dict[str, Any]:
    _authorize(request, account, group_id, write=True)
    content = await file.read()
    try:
        upload_kind(
            file.filename or "upload.pdf",
            content,
            file.content_type,
            allow_docx="docx" in _formats(request),
        )
        items = await client.upload(
            filename=file.filename or "upload.pdf",
            content=content,
            content_type=file.content_type,
            group_id=group_id,
        )
    except GroupDocumentsError as exc:
        raise http_error(exc) from exc
    return {"group_id": group_id, "documents": [item_payload(item) for item in items]}


@router.get("/jobs/{job_id}")
async def get_group_document_job(
    job_id: str,
    request: Request,
    client: Annotated[GroupDocumentsClient, Depends(get_group_documents)],
    account: Annotated[Account, Depends(get_current_account)],
    group_id: str = GROUP_ID,
) -> dict[str, Any]:
    _authorize(request, account, group_id, write=False)
    try:
        job = await client.job_status(job_id)
        # Job musi należeć do dokumentu z tej grupy; 404 (nie 403), by nie zdradzać istnienia.
        if not job.doc_id or group_id not in await _job_doc_groups(client, job.doc_id):
            raise HTTPException(status_code=404, detail="job_not_found")
    except GroupDocumentsError as exc:
        raise http_error(exc) from exc
    return job_payload(job)


async def _job_doc_groups(client: GroupDocumentsClient, doc_id: str) -> list[str]:
    try:
        return await client.document_group_ids(doc_id)
    except GroupDocumentsError as exc:
        if exc.status_code == 404:
            return []
        raise


@router.get("/{doc_id}/chunks")
async def list_document_chunks(
    doc_id: UUID,
    request: Request,
    client: Annotated[GroupDocumentsClient, Depends(get_group_documents)],
    account: Annotated[Account, Depends(get_current_account)],
    group_id: str = GROUP_ID,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 20,
) -> dict[str, Any]:
    """Podgląd fragmentów: dostęp jak do listy **oraz** dokument musi należeć do tej grupy.

    Klucz Raggera widzi dokumenty wszystkich grup, więc bez drugiego warunku członek dowolnej
    grupy czytałby cudzy dokument po ``doc_id``.
    """
    _authorize(request, account, group_id, write=False)
    ragger_id = str(doc_id)
    try:
        if group_id not in await client.document_group_ids(ragger_id):
            raise HTTPException(status_code=404, detail="document_not_found")
        page = await client.document_chunks(ragger_id, offset=offset, limit=limit)
    except GroupDocumentsError as exc:
        raise http_error(exc) from exc
    return chunk_page_payload(ragger_id, page)


async def _has_active_analysis(analyze: AnalyzeReindexClient, group_id: str, doc_id: str) -> bool:
    """Sesja tego dokumentu albo całej grupy: publikacja mogłaby przywrócić treść do indeksu."""
    for scope in (scope_path(group_id, None), scope_path(group_id, doc_id)):
        _, payload = await analyze.request(
            "GET", f"{scope}/sessions", params={"limit": "100"}, body=None
        )
        rows = payload.get("items") if isinstance(payload, dict) else None
        if not isinstance(rows, list):
            raise GroupDocumentsError("ragger_unavailable", status_code=502)
        if any(isinstance(row, dict) and row.get("state") in ACTIVE_STATES for row in rows):
            return True
    return False


@router.delete("/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_group_document(
    doc_id: UUID,
    request: Request,
    client: Annotated[GroupDocumentsClient, Depends(get_group_documents)],
    account: Annotated[Account, Depends(get_current_account)],
    group_id: str = GROUP_ID,
) -> None:
    """„Usuń z grupy”: właściciel/admin; dokument trafia do kosza Raggera (bez ``purge``).

    Ragger nie ma odpięcia od jednej grupy, więc dokument w wielu grupach jest blokowany.
    """
    _authorize(request, account, group_id, write=True)
    ragger_id = str(doc_id)
    try:
        groups = await client.document_group_ids(ragger_id)
        if group_id not in groups:
            raise HTTPException(status_code=404, detail="document_not_found")
        if set(groups) != {group_id}:
            raise GroupDocumentsError("document_in_multiple_groups", status_code=409)
        item = next(
            (i for i in await client.list_documents(group_id) if i.doc_id == ragger_id), None
        )
        if item is None:
            raise HTTPException(status_code=404, detail="document_not_found")
        # Worker Raggera kończący ingest przywróciłby fragmenty do wyszukiwania.
        if item.status in _INGEST_PENDING:
            raise GroupDocumentsError("document_not_ready", status_code=409)
        analyze: AnalyzeReindexClient = request.app.state.analyze_reindex
        if await _has_active_analysis(analyze, group_id, ragger_id):
            raise GroupDocumentsError("analysis_active", status_code=409)
        await client.trash_document(ragger_id)
    except GroupDocumentsError as exc:
        raise http_error(exc) from exc
    logger.info("group document trashed", extra={"stage": "group_documents"})
