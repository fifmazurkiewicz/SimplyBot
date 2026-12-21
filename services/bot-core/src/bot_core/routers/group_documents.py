"""Dokumenty grup (proxy → Ragger): lista dla uprawnionych, wgrywanie dla właściciela/admina."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status

from bot_core.accounts.deps import get_current_account
from bot_core.accounts.store import Account
from bot_core.doc_groups import DEFAULT_GROUP, DocGroupStore
from bot_core.group_documents import (
    GROUP_ID,
    MAX_UPLOAD_BYTES,
    GroupDocumentsClient,
    GroupDocumentsError,
    item_payload,
    job_payload,
    upload_kind,
)

router = APIRouter(prefix="/v1/group-documents", tags=["group-documents"])


def get_group_documents(request: Request) -> GroupDocumentsClient:
    client: GroupDocumentsClient = request.app.state.group_documents
    return client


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
        raise HTTPException(status_code=exc.status_code, detail=exc.code) from exc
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
        raise HTTPException(status_code=exc.status_code, detail=exc.code) from exc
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
    except GroupDocumentsError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.code) from exc
    return job_payload(job)
