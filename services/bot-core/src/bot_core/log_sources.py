"""Skąd konsola admina bierze logi: bufor bot-core, serwisy wewnętrzne i Ragger.

Każde źródło zwraca ten sam kształt wpisu; awaria lub brak uprawnienia to `status`
w odpowiedzi 200, żeby UI nie pomylił ich z brakiem uprawnień zalogowanego użytkownika.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

import httpx
import logbuffer

Service = Literal["bot-core", "voice-gateway", "mock-bank", "ragger"]
Status = Literal["ok", "not_configured", "forbidden", "unavailable"]

RAGGER_FORBIDDEN = "brak uprawnienia logs w kluczu Raggera"
_DETAILS = {
    "not_configured": "źródło logów nie jest skonfigurowane",
    "forbidden": "serwis odrzucił token bot-core",
    "unavailable": "serwis nie odpowiada",
}
_TIMEOUT_S = 3.0


@dataclass(frozen=True)
class Logs:
    status: Status = "ok"
    detail: str | None = None
    items: list[dict[str, Any]] = field(default_factory=list)


def _failed(status: Status, detail: str | None = None) -> Logs:
    return Logs(status, detail or _DETAILS[status])


@dataclass(frozen=True)
class Upstream:
    """Zdalne źródło: klient HTTP, pełny URL (lub ścieżka klienta) i nagłówki."""

    url: str
    headers: dict[str, str] = field(default_factory=dict)
    http: httpx.AsyncClient | None = None


def _first(row: dict[str, Any], *names: str) -> Any:
    return next((row[name] for name in names if row.get(name) is not None), None)


def _normalize(row: dict[str, Any]) -> dict[str, Any]:
    """Tolerancyjnie wobec schematu (kontrakt logów Raggera nie jest jeszcze przypięty)."""
    known = {
        "ts": ("ts", "timestamp", "time"),
        "level": ("level", "levelname", "severity"),
        "logger": ("logger", "name", "source"),
        "msg": ("msg", "message", "event"),
        **{name: (name,) for name in logbuffer.FIELDS},
    }
    used = {name for names in known.values() for name in names} | {"details", "seq"}
    entry = {key: _first(row, *names) for key, names in known.items()}
    entry["level"] = str(entry["level"] or "INFO").upper()
    entry["msg"] = str(entry["msg"] or "")
    details = row.get("details")
    entry["details"] = {
        **(details if isinstance(details, dict) else {}),
        **{k: v for k, v in row.items() if k not in used},
    }
    clean: dict[str, Any] = logbuffer.scrub(entry)
    return clean


class LogSources:
    def __init__(self, buffer: logbuffer.LogBuffer, upstreams: dict[str, Upstream]) -> None:
        self._buffer = buffer
        self.upstreams = upstreams

    async def fetch(self, service: Service, *, limit: int, **filters: str | None) -> Logs:
        if service == "bot-core":
            items = self._buffer.query(limit=limit, **filters)
            return Logs(items=[_keyed(item) for item in items])
        upstream = self.upstreams.get(service)
        if upstream is None or upstream.http is None:
            return _failed("not_configured")
        params = {k: v for k, v in filters.items() if v} | {"limit": str(limit)}
        try:
            response = await upstream.http.get(
                upstream.url,
                params=params,
                headers=upstream.headers,
                timeout=_TIMEOUT_S,
                follow_redirects=False,
            )
        except httpx.HTTPError:
            return _failed("unavailable")
        if service == "ragger" and response.status_code in (401, 403, 404):
            return _failed("forbidden", RAGGER_FORBIDDEN)
        if response.status_code in (401, 403):
            return _failed("forbidden")
        if response.status_code != 200:
            return _failed("unavailable")
        try:
            body = response.json()
        except ValueError:
            return _failed("unavailable")
        rows = _first(body, "items", "entries", "logs") if isinstance(body, dict) else body
        if not isinstance(rows, list):
            return _failed("unavailable")
        entries = [_normalize(row) for row in rows if isinstance(row, dict)]
        # Filtrujemy też u siebie: nie zakładamy, że źródło rozumie wszystkie parametry.
        kept = [entry for entry in entries if logbuffer.matches(entry, **filters)]
        return Logs(items=[_keyed(entry) for entry in kept[-limit:]])


def _keyed(entry: dict[str, Any]) -> dict[str, Any]:
    """`key` pozwala strumieniowi i UI nie dublować wpisów (bez kursora po stronie źródła)."""
    return {**entry, "key": logbuffer.entry_key(entry)}
