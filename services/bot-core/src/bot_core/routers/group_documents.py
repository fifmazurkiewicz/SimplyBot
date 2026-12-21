"""F1: admin — dokumenty grupy simplybot (proxy → Ragger)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status

from bot_core.accounts.deps import require_admin
from bot_core.accounts.store import Account
from bot_core.group_documents import (
    GROUP_ID,
    MAX_UPLOAD_BYTES,
    GroupDocumentsClient,
    GroupDocumentsError,
    item_payload,
    job_payload,
    upload_kind,
)

router = APIRouter(prefix="/v1/admin/group-documents", tags=["group-documents"])


def get_group_documents(request: Request) -> GroupDocumentsClient:
    client: GroupDocumentsClient = request.app.state.group_documents
    return client


def _formats(request: Request) -> list[str]:
    return ["pdf", "docx"] if request.app.state.settings.group_docs_docx_enabled else ["pdf"]


@router.get("")
async def list_group_documents(
    request: Request,
    client: Annotated[GroupDocumentsClient, Depends(get_group_documents)],
    _admin: Annotated[Account, Depends(require_admin)],
) -> dict[str, Any]:
    try:
        items = await client.list_documents()
    except GroupDocumentsError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.code) from exc
    return {
        "group_id": GROUP_ID,
        "documents": [item_payload(item) for item in items],
        "upload": {"formats": _formats(request), "max_bytes": MAX_UPLOAD_BYTES},
    }


@router.post("", status_code=status.HTTP_202_ACCEPTED)
async def upload_group_document(
    request: Request,
    client: Annotated[GroupDocumentsClient, Depends(get_group_documents)],
    _admin: Annotated[Account, Depends(require_admin)],
    file: Annotated[UploadFile, File()],
) -> dict[str, Any]:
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
        )
    except GroupDocumentsError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.code) from exc
    return {"group_id": GROUP_ID, "documents": [item_payload(item) for item in items]}


@router.get("/jobs/{job_id}")
async def get_group_document_job(
    job_id: str,
    client: Annotated[GroupDocumentsClient, Depends(get_group_documents)],
    _admin: Annotated[Account, Depends(require_admin)],
) -> dict[str, Any]:
    try:
        job = await client.job_status(job_id)
    except GroupDocumentsError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.code) from exc
    return job_payload(job)
