"""Konsola logów admina: migawka i strumień SSE z czterech źródeł. Tylko rola admin."""

import asyncio
import json
from collections.abc import AsyncIterator
from dataclasses import asdict
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent

from bot_core.accounts.deps import COOKIE_SESSION, require_admin
from bot_core.accounts.store import Account, AccountStore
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


def _still_admin(request: Request) -> bool:
    """Długi strumień kończy się po wylogowaniu lub utracie sesji (bez jej przedłużania)."""
    accounts: AccountStore = request.app.state.accounts
    session = accounts.get_session(request.cookies.get(COOKIE_SESSION, ""))
    if session is None:
        return False
    idle = request.app.state.settings.session_idle_timeout_min_admin
    account = accounts.get_by_id(session.account_id)
    return (
        account is not None
        and account.role == "admin"
        and accounts.session_valid(session, idle_minutes=idle)
    )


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
    _admin: Annotated[Account, Depends(require_admin)],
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
