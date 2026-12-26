"""Dokumenty grup (proxy → Ragger): lista dla uprawnionych, wgrywanie dla właściciela/admina."""

from __future__ import annotations

import logging
from typing import Annotated, Any
from urllib.parse import quote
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


async def _sessions(analyze: AnalyzeReindexClient, scope: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    params = {"limit": "100"}
    while True:
        _, payload = await analyze.request("GET", f"{scope}/sessions", params=params, body=None)
        page = payload.get("items") if isinstance(payload, dict) else None
        if not isinstance(page, list):
            raise GroupDocumentsError("ragger_unavailable", status_code=502)
        rows += [row for row in page if isinstance(row, dict)]
        cursor = payload.get("next_cursor")
        if not cursor or cursor == params.get("cursor"):
            return rows
        params = {"limit": "100", "cursor": str(cursor)}


async def _analyses(
    analyze: AnalyzeReindexClient, group_id: str, doc_id: str, *, other_documents: bool
) -> list[dict[str, Any]]:
    """Sesje do usunięcia razem z dokumentem: aktywne oraz opublikowane, które go obejmują.

    Sesja grupy z ``shared`` dotyczy też innych dokumentów: jej przerwanie lub wycofanie je rusza.
    """
    found: list[dict[str, Any]] = []
    for scope, target in (("document", doc_id), ("group", None)):
        for row in await _sessions(analyze, scope_path(group_id, target)):
            state = row.get("state")
            if state not in ACTIVE_STATES and state != "published":
                continue
            shared = scope == "group" and other_documents
            progress = row.get("progress")
            progress = progress if isinstance(progress, dict) else {}
            covered = progress.get("covered_docs")
            if scope == "group" and state == "published" and isinstance(covered, list):
                touched = {*covered, *(progress.get("excluded_docs") or [])}
                if doc_id not in touched:
                    continue
                shared = bool(touched - {doc_id})
            found.append(
                {
                    "session_id": str(row.get("session_id")),
                    "scope": scope,
                    "state": state,
                    "shared": shared,
                }
            )
    return found


def _consent(session: dict[str, Any]) -> str:
    """Zgoda dotyczy sesji i tego, co się z nią stanie (usunięcie albo wycofanie publikacji)."""
    kind = "published" if session["state"] == "published" else "active"
    return f"{session['session_id']}:{kind}"


async def _discard_analyses(
    analyze: AnalyzeReindexClient, group_id: str, doc_id: str, sessions: list[dict[str, Any]]
) -> None:
    """Najpierw usuwa aktywne sesje, potem wycofuje publikacje; przerywa na pierwszym błędzie."""
    cancelled = False
    rolled_back = False
    for session in sorted(sessions, key=lambda row: row["state"] == "published"):
        published = session["state"] == "published"
        scope = scope_path(group_id, doc_id if session["scope"] == "document" else None)
        path = f"{scope}/sessions/{quote(session['session_id'], safe='')}"
        try:
            if published:
                await analyze.request("POST", f"{path}/rollback", params={}, body=None)
                rolled_back = True
            else:
                await analyze.request("DELETE", path, params={}, body=None)
                cancelled = True
        except GroupDocumentsError as exc:
            if rolled_back or cancelled:
                raise _kept(exc, rolled_back=rolled_back) from exc
            if exc.status_code == 429:
                raise
            raise GroupDocumentsError(
                "analysis_removal_failed", status_code=exc.status_code
            ) from exc


def _kept(exc: GroupDocumentsError, *, rolled_back: bool) -> GroupDocumentsError:
    """Błąd po częściowej zmianie: klient musi wiedzieć, co już się stało."""
    return GroupDocumentsError(
        "publication_rolled_back_document_kept"
        if rolled_back
        else "analysis_cancelled_document_kept",
        status_code=exc.status_code,
        retry_after=exc.retry_after,
    )


async def _removable_document(
    client: GroupDocumentsClient, group_id: str, doc_id: str
) -> tuple[list[str], bool]:
    """Sprawdza, że dokument można usunąć z grupy.

    Zwraca identyfikatory dokumentów grupy i znacznik „to jedyna grupa dokumentu”.
    """
    groups = await client.document_group_ids(doc_id)
    if group_id not in groups:
        raise HTTPException(status_code=404, detail="document_not_found")
    items = await client.list_documents(group_id)
    item = next((i for i in items if i.doc_id == doc_id), None)
    if item is None:
        raise HTTPException(status_code=404, detail="document_not_found")
    # Worker Raggera kończący ingest przywróciłby fragmenty do wyszukiwania.
    if item.status in _INGEST_PENDING:
        raise GroupDocumentsError("document_not_ready", status_code=409)
    return [i.doc_id for i in items], len(groups) == 1


@router.get("/{doc_id}/analysis")
async def get_document_analyses(
    doc_id: UUID,
    request: Request,
    client: Annotated[GroupDocumentsClient, Depends(get_group_documents)],
    account: Annotated[Account, Depends(get_current_account)],
    group_id: str = GROUP_ID,
) -> dict[str, Any]:
    """Co zniknie razem z dokumentem — treść ostrzeżenia w potwierdzeniu usunięcia."""
    _authorize(request, account, group_id, write=True)
    ragger_id = str(doc_id)
    analyze: AnalyzeReindexClient = request.app.state.analyze_reindex
    try:
        documents, last_group = await _removable_document(client, group_id, ragger_id)
        sessions = await _analyses(analyze, group_id, ragger_id, other_documents=len(documents) > 1)
    except GroupDocumentsError as exc:
        raise http_error(exc) from exc
    return {"sessions": sessions, "last_group": last_group}


@router.delete("/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_group_document(
    doc_id: UUID,
    request: Request,
    client: Annotated[GroupDocumentsClient, Depends(get_group_documents)],
    account: Annotated[Account, Depends(get_current_account)],
    group_id: str = GROUP_ID,
    discard: Annotated[list[str], Query()] = [],  # noqa: B006
) -> None:
    """„Usuń z grupy”: właściciel/admin; dokument jest odpinany TYLKO od tej grupy.

    Przy ostatniej grupie dokument trafia do kosza Raggera (bez ``purge``). Ragger przy odpięciu
    nie rusza sesji analizy, więc sesje tej grupy obejmujące dokument są usuwane/wycofywane
    (za zgodą) tak samo jak przy koszu — inaczej publikacja wskazywałaby dokument spoza grupy.
    Analizy usuwamy tylko te, które użytkownik potwierdził w ``discard`` (``sesja:active``
    albo ``sesja:published``); inny stan → 409 i nic się nie zmienia.
    """
    _authorize(request, account, group_id, write=True)
    ragger_id = str(doc_id)
    analyze: AnalyzeReindexClient = request.app.state.analyze_reindex
    try:
        documents, last_group = await _removable_document(client, group_id, ragger_id)
        sessions = await _analyses(analyze, group_id, ragger_id, other_documents=len(documents) > 1)
        if any(_consent(session) not in discard for session in sessions):
            raise GroupDocumentsError("analysis_active", status_code=409)
        await _discard_analyses(analyze, group_id, ragger_id, sessions)
        try:
            if last_group:
                await client.trash_document(ragger_id)
            else:
                await client.detach_document(ragger_id, group_id)
        except GroupDocumentsError as exc:
            # „Już w koszu” / „nie ma go” to nie „dokument został”.
            if not sessions or exc.code in ("document_not_found", "document_in_trash"):
                raise
            rolled_back = any(s["state"] == "published" for s in sessions)
            raise _kept(exc, rolled_back=rolled_back) from exc
    except GroupDocumentsError as exc:
        raise http_error(exc) from exc
    logger.info("group document removed", extra={"stage": "group_documents"})
