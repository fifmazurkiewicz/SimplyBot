"""D-148: „Analizuj i reindeksuj” — proxy do Raggera (klucz zostaje w bot-core).

Uprawnienia sprawdza bot-core: tylko właściciel grupy lub admin. Ścieżki pod sesją są
z zamkniętej listy, więc przeglądarka nie dosięgnie innych endpointów Raggera.
"""

from __future__ import annotations

import json
import re
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse

from bot_core.accounts.deps import get_current_account
from bot_core.accounts.store import Account
from bot_core.analyze_reindex import AnalyzeReindexClient, scope_path
from bot_core.group_documents import GroupDocumentsClient, GroupDocumentsError
from bot_core.routers.group_documents import _authorize

router = APIRouter(prefix="/v1/analyze-reindex", tags=["analyze-reindex"])

_ID = r"[A-Za-z0-9_-]{1,80}"
_SESSION = rf"sessions/{_ID}"
_ROUTES: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (method, re.compile(pattern))
    for method, pattern in (
        ("GET", "sessions"),
        ("POST", "sessions"),
        ("GET", _SESSION),
        ("DELETE", _SESSION),
        ("GET", rf"{_SESSION}/(messages|plan|items|events)"),
        ("POST", rf"{_SESSION}/(messages|plan/approve|publish|rollback)"),
        ("PATCH", rf"{_SESSION}/items/{_ID}"),
        ("POST", rf"{_SESSION}/items/{_ID}/undo"),
    )
)
_QUERY = frozenset({"state", "cursor", "limit", "status", "flagged", "after_seq"})
_MAX_BODY_BYTES = 128 * 1024


def get_analyze_client(request: Request) -> AnalyzeReindexClient:
    client: AnalyzeReindexClient = request.app.state.analyze_reindex
    return client


Current = Annotated[Account, Depends(get_current_account)]
Client = Annotated[AnalyzeReindexClient, Depends(get_analyze_client)]


async def _authorize_document(
    request: Request, account: Account, group_id: str, doc_id: str
) -> None:
    """Dokument musi być w grupie, a konto zarządzać **wszystkimi** jego grupami.

    Ragger sam wybiera grupę sesji dokumentu, więc prawo do jednej z nich to za mało.
    """
    documents: GroupDocumentsClient = request.app.state.group_documents
    try:
        groups = await documents.document_group_ids(doc_id)
    except GroupDocumentsError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.code) from exc
    if group_id not in groups:
        raise HTTPException(status_code=404, detail="document_not_found")
    for other in groups:
        _authorize(request, account, other, write=True)


async def _body(request: Request, path: str) -> dict[str, Any] | None:
    raw = await request.body()
    if not raw:
        return None
    if len(raw) > _MAX_BODY_BYTES:
        raise HTTPException(status_code=413, detail="too_large")
    try:
        body = json.loads(raw)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="invalid_body") from exc
    if not isinstance(body, dict):
        raise HTTPException(status_code=422, detail="invalid_body")
    # Modele generatora i weryfikatora ustawia operator, nie przeglądarka.
    if path == "sessions" and set(body) - {"max_cost_usd"}:
        raise HTTPException(status_code=422, detail="invalid_body")
    return body


async def _forward(
    request: Request, client: AnalyzeReindexClient, group_id: str, doc_id: str | None, path: str
) -> Response:
    method = request.method
    if not any(m == method and pattern.fullmatch(path) for m, pattern in _ROUTES):
        raise HTTPException(status_code=404, detail="not_found")
    target = f"{scope_path(group_id, doc_id)}/{path}"
    params = {k: v for k, v in request.query_params.items() if k in _QUERY}
    try:
        if path.endswith("/events"):
            stream = await client.stream(
                target, params=params, last_event_id=request.headers.get("last-event-id")
            )
            return StreamingResponse(
                stream,
                media_type="text/event-stream",
                headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
            )
        status, payload = await client.request(
            method, target, params=params, body=await _body(request, path)
        )
    except GroupDocumentsError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.code) from exc
    return JSONResponse(payload, status_code=status)


METHODS = ["GET", "POST", "PATCH", "DELETE"]


@router.api_route("/groups/{group_id}/documents/{doc_id}/{path:path}", methods=METHODS)
async def document_session(
    group_id: str, doc_id: UUID, path: str, request: Request, account: Current, client: Client
) -> Response:
    _authorize(request, account, group_id, write=True)
    await _authorize_document(request, account, group_id, str(doc_id))
    return await _forward(request, client, group_id, str(doc_id), path)


@router.api_route("/groups/{group_id}/{path:path}", methods=METHODS)
async def group_session(
    group_id: str, path: str, request: Request, account: Current, client: Client
) -> Response:
    _authorize(request, account, group_id, write=True)
    return await _forward(request, client, group_id, None, path)
