"""Konsola logów admina: migawka i strumień SSE z czterech źródeł. Tylko rola admin."""

import asyncio
import json
from collections.abc import AsyncIterator
from dataclasses import asdict
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent

from bot_core.accounts.deps import require_admin, resolve_session
from bot_core.accounts.store import Account
from bot_core.log_sources import LogSources, Service

router = APIRouter(prefix="/v1/admin/logs", tags=["admin-logs"])

Level = Literal["DEBUG", "INFO", "WARNING", "ERROR"]


def get_filters(
    level: Level | None = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    conversation_id: Annotated[str | None, Query(max_length=64)] = None,
    request_id: Annotated[str | None, Query(max_length=64)] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> dict[str, object]:
    return {
        "level": level,
        "q": q,
        "conversation_id": conversation_id,
        "request_id": request_id,
        "limit": limit,
    }


Filters = Annotated[dict[str, object], Depends(get_filters)]


def _admin_without_touch(request: Request) -> Account:
    """Jak `require_admin`, ale bez przedłużania sesji.

    Przeglądarka sama wznawia strumień, więc otwarta zakładka omijałaby limit bezczynności.
    """
    state = request.app.state
    resolved = resolve_session(request, state.accounts, state.settings, touch=False)
    if resolved is None:
        raise HTTPException(status_code=401, detail={"error": {"code": "unauthenticated"}})
    account = resolved[0]
    if account.role != "admin" or account.must_change_password:
        raise HTTPException(status_code=403, detail={"error": {"code": "forbidden"}})
    return account


def _still_admin(request: Request) -> bool:
    """Długi strumień kończy się po wylogowaniu, wygaśnięciu lub utracie roli."""
    try:
        _admin_without_touch(request)
    except HTTPException:
        return False
    return True


@router.get("/{service}")
async def get_logs(
    service: Service,
    filters: Filters,
    request: Request,
    _admin: Annotated[Account, Depends(require_admin)],
) -> dict[str, object]:
    sources: LogSources = request.app.state.log_sources
    result = await sources.fetch(service, **filters)  # type: ignore[arg-type]
    return {"service": service, **asdict(result)}


@router.get("/{service}/stream", response_class=EventSourceResponse)
async def stream_logs(
    service: Service,
    filters: Filters,
    request: Request,
    _admin: Annotated[Account, Depends(_admin_without_touch)],
) -> AsyncIterator[ServerSentEvent]:
    """Zdarzenia: `status` (przy zmianie), `logs` (tylko nowe wpisy), `end` (połącz ponownie)."""
    sources: LogSources = request.app.state.log_sources
    loop = asyncio.get_running_loop()
    deadline = loop.time() + request.app.state.log_stream_max_s
    seen: set[str] = set()
    last_status: tuple[str, str | None] | None = None
    while _still_admin(request):
        result = await sources.fetch(service, **filters)  # type: ignore[arg-type]
        if (result.status, result.detail) != last_status:
            last_status = (result.status, result.detail)
            yield ServerSentEvent(
                event="status",
                raw_data=json.dumps({"status": result.status, "detail": result.detail}),
            )
        fresh = [item for item in result.items if item["key"] not in seen]
        if result.status == "ok":
            seen = {item["key"] for item in result.items}
        if fresh:
            yield ServerSentEvent(event="logs", raw_data=json.dumps({"items": fresh}, default=str))
        if loop.time() >= deadline:
            break
        # Ragger to sieć zewnętrzna: odpytujemy go rzadziej niż lokalne bufory.
        await asyncio.sleep(2.0 if service == "ragger" else 1.0)
    yield ServerSentEvent(event="end", raw_data="{}")
