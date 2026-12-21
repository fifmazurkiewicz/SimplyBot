"""Logi JSON w pierścieniowym buforze + kontekst żądania (konsola logów admina).

Bufor jest jeden na proces i żyje w pamięci (restart go czyści). Każdy wpis przechodzi
przez `scrub` — klucze, tokeny i ciasteczka nie mają prawa się w nim znaleźć.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
import time
import uuid
from collections import deque
from collections.abc import Iterable, Iterator, MutableMapping
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

CAPACITY = 2000
MAX_LIMIT = 500
REQUEST_ID_HEADER = "X-Request-Id"
CONVERSATION_ID_HEADER = "X-Conversation-Id"
# Pola z własną kolumną/filtrem; reszta `extra=` trafia do `details`.
FIELDS = ("request_id", "conversation_id", "turn_id", "route", "status", "duration_ms")
# Ścieżki, których nie logujemy: odpytywanie samych logów zasypałoby bufor.
LOG_PATHS = ("/internal/logs", "/v1/admin/logs")

_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_PATH_CONVERSATION = re.compile(r"/v1/conversations/([A-Za-z0-9._-]{1,64})(?:/|$)")
_STANDARD = frozenset(vars(logging.makeLogRecord({}))) | {"message", "asctime", "color_message"}
_MAX_TEXT = 4000

_context: ContextVar[dict[str, str] | None] = ContextVar("logbuffer_context", default=None)


def new_request_id() -> str:
    return uuid.uuid4().hex


def valid_id(value: str | None) -> str | None:
    """Identyfikator od klienta przyjmujemy tylko w bezpiecznym formacie (log injection)."""
    return value if value and _ID.match(value) else None


def current() -> dict[str, str]:
    return dict(_context.get() or {})


def bind(**values: str | None) -> None:
    """Dopisuje pola do bieżącego kontekstu; poza kontekstem nic nie robi.

    Kontekst to wspólny, mutowalny słownik: wartość ustawiona w zadaniu potomnym
    widać też w linii kończącej żądanie.
    """
    context = _context.get()
    if context is None:
        return
    for key, value in values.items():
        if value is None:
            context.pop(key, None)
        else:
            context[key] = value


@contextmanager
def log_context(**values: str | None) -> Iterator[None]:
    token = _context.set({k: v for k, v in values.items() if v is not None})
    try:
        yield
    finally:
        _context.reset(token)


def correlation_headers() -> dict[str, str]:
    context = _context.get() or {}
    headers = {REQUEST_ID_HEADER: context.get("request_id") or new_request_id()}
    if conversation_id := context.get("conversation_id"):
        headers[CONVERSATION_ID_HEADER] = conversation_id
    return headers


# --- sekrety ---------------------------------------------------------------------------
_secrets: set[str] = set()
_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{8,}"), r"\1 ***"),
    (re.compile(r"\b(sk|pk)-[A-Za-z0-9_-]{10,}"), "***"),
    (re.compile(r"\bAIza[0-9A-Za-z_-]{20,}"), "***"),
    (
        re.compile(
            r"(?i)((?:api[_-]?key|token|secret|password|passwd|authorization|cookie"
            r"|sb_session|sb_csrf|(?<=[?&])key)[\"']?\s*[:=]\s*[\"']?)[^\s\"'&,;}]{4,}"
        ),
        r"\1***",
    ),
)
_SECRET_KEY = re.compile(r"(?i)(api[_-]?key|secret|password|authorization|cookie|(^|_)token$)")


def register_secrets(values: Iterable[str]) -> None:
    """Skonfigurowane sekrety wycinamy dosłownie, także gdy nie pasują do żadnego wzorca."""
    _secrets.update(value for value in values if len(value) >= 6)


def scrub(value: Any, depth: int = 0, *, max_text: int = _MAX_TEXT, max_depth: int = 4) -> Any:
    if isinstance(value, str):
        for secret in _secrets:
            value = value.replace(secret, "***")
        for pattern, replacement in _PATTERNS:
            value = pattern.sub(replacement, value)
        return value[:max_text]
    if value is None or isinstance(value, bool | int | float):
        return value
    limits: dict[str, Any] = {"max_text": max_text, "max_depth": max_depth}
    if depth >= max_depth:
        return "…"
    if isinstance(value, dict):
        return {
            str(k): "***" if _SECRET_KEY.search(str(k)) else scrub(v, depth + 1, **limits)
            for k, v in value.items()
        }
    if isinstance(value, list | tuple | set):
        return [scrub(item, depth + 1, **limits) for item in value]
    return scrub(str(value), depth, **limits)


# --- wpisy -----------------------------------------------------------------------------
def to_entry(record: logging.LogRecord) -> dict[str, Any]:
    details: dict[str, Any] = {k: v for k, v in vars(record).items() if k not in _STANDARD}
    # `latency.log_extra` pakuje conversation_id do słownika latencji.
    latency = details.get("latency_ms")
    if isinstance(latency, dict) and "conversation_id" in latency:
        latency = dict(latency)
        details.setdefault("conversation_id", latency.pop("conversation_id"))
        details["latency_ms"] = latency
    fields: dict[str, Any] = current()
    fields.update({k: details.pop(k) for k in FIELDS if k in details})
    trace = record.exc_text
    if not trace and record.exc_info and record.exc_info[0] is not None:
        trace = logging.Formatter().formatException(record.exc_info)
    entry = {
        "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
        "level": record.levelname,
        "logger": record.name,
        "msg": record.getMessage(),
        **{k: fields.get(k) for k in FIELDS},
        "details": details,
    }
    clean: dict[str, Any] = scrub(entry)
    if trace:
        # Typ i komunikat błędu są na końcu: maskujemy całość, potem zostawiamy ogon.
        clean["details"]["exception"] = scrub(trace, max_text=len(trace) + 1000)[-_MAX_TEXT:]
    return clean


def entry_key(entry: dict[str, Any]) -> str:
    raw = json.dumps(entry, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()[:20]


def matches(
    entry: dict[str, Any],
    *,
    level: str | None = None,
    q: str | None = None,
    conversation_id: str | None = None,
    request_id: str | None = None,
) -> bool:
    if level:
        levels = logging.getLevelNamesMapping()
        if levels.get(str(entry.get("level", "")).upper(), 0) < levels.get(level.upper(), 0):
            return False
    if conversation_id and entry.get("conversation_id") != conversation_id:
        return False
    if request_id and entry.get("request_id") != request_id:
        return False
    return not q or q.casefold() in json.dumps(entry, ensure_ascii=False, default=str).casefold()


class LogBuffer:
    def __init__(self, capacity: int = CAPACITY) -> None:
        self._entries: deque[dict[str, Any]] = deque(maxlen=capacity)
        self._lock = threading.Lock()
        self._seq = 0

    def append(self, entry: dict[str, Any]) -> None:
        with self._lock:
            self._seq += 1
            self._entries.append({"seq": self._seq, **entry})

    def query(self, *, limit: int = MAX_LIMIT, **filters: str | None) -> list[dict[str, Any]]:
        with self._lock:
            entries = list(self._entries)
        found = [entry for entry in entries if matches(entry, **filters)]
        return found[-max(1, min(limit, MAX_LIMIT)) :]


class _Handler(logging.Handler):
    def __init__(self, buffer: LogBuffer) -> None:
        super().__init__(logging.INFO)
        self.buffer = buffer

    def emit(self, record: logging.LogRecord) -> None:
        try:
            # httpx loguje każde odpytanie logów — nie zapętlamy bufora.
            if record.name == "httpx" and any(p in record.getMessage() for p in LOG_PATHS):
                return
            entry = to_entry(record)
            self.buffer.append(entry)
        except Exception:
            self.handleError(record)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return json.dumps(to_entry(record), ensure_ascii=False, default=str)


_buffer = LogBuffer()
_installed = False


def install() -> LogBuffer:
    """Idempotentnie: bufor + linie JSON na stderr dla logów aplikacji i błędów uvicorn."""
    global _installed  # noqa: PLW0603
    if not _installed:
        stream = logging.StreamHandler()
        stream.setFormatter(JsonFormatter())
        stream.setLevel(logging.INFO)
        root = logging.getLogger()
        root.addHandler(_Handler(_buffer))
        root.addHandler(stream)
        if root.level == logging.NOTSET or root.level > logging.INFO:
            root.setLevel(logging.INFO)
        # "uvicorn" nie propaguje do roota; jego własny handler zostaje.
        logging.getLogger("uvicorn").addHandler(_Handler(_buffer))
        _installed = True
    return _buffer


# --- middleware ASGI -------------------------------------------------------------------
_access = logging.getLogger("http")


class RequestContextMiddleware:
    """Czyste ASGI (nie BaseHTTPMiddleware): nie buforuje SSE i nie gubi contextvars."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: MutableMapping[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        path: str = scope["path"]
        request_id = valid_id(headers.get("x-request-id")) or new_request_id()
        conversation_id = valid_id(headers.get("x-conversation-id"))
        if conversation_id is None and (found := _PATH_CONVERSATION.search(path)):
            conversation_id = found.group(1)
        status = 500
        began = time.perf_counter()

        async def send_with_id(message: MutableMapping[str, Any]) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message["headers"] = [
                    *message.get("headers", []),
                    (b"x-request-id", request_id.encode()),
                ]
            await send(message)

        with log_context(request_id=request_id, conversation_id=conversation_id, route=path):
            try:
                await self.app(scope, receive, send_with_id)
            except Exception:
                # Tu kontekst jeszcze istnieje; log uvicorn powstaje już bez request_id.
                _access.exception("unhandled error")
                raise
            finally:
                if path != "/health" and not path.startswith(LOG_PATHS):
                    # 401 poniżej progu bufora: anonimowy zalew nie wypchnie prawdziwych wpisów.
                    level = logging.DEBUG if status == 401 else logging.INFO
                    _access.log(
                        logging.ERROR if status >= 500 else level,
                        "%s %s",
                        scope["method"],
                        path,
                        extra={
                            "status": status,
                            "duration_ms": int((time.perf_counter() - began) * 1000),
                        },
                    )
