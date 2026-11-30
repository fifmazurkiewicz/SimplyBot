"""Trace'y rozmów Track A w Langfuse (EVAL-04, D-22, D-83).

Jeden trace na rozmowę (`trace_id` = `conversation_id`), span na turę, span/generation na etap.
Treść wypowiedzi i odpowiedzi trafia tylko po redakcji PII (`redaction`); sloty jako same
nazwy, wiedza jako id dokumentów, narzędzia mock-banku bez argumentów i wyników.
Wyłączone bez `LANGFUSE_*`; awaria Langfuse nigdy nie psuje rozmowy (wysyłka w tle).
"""

import hashlib
import json
import logging
import math
import queue
import re
import threading
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Protocol
from urllib.parse import urlparse

import httpx

from bot_core import openrouter
from bot_core.classifier import Classification, IntentClassifier
from bot_core.config import Settings
from bot_core.conversations import Conversation
from bot_core.knowledge import KnowledgeClient, SearchResult
from bot_core.redaction import redact, redact_value

logger = logging.getLogger(__name__)

_SCORE_NAME = re.compile(r"^[a-z][a-z0-9_.-]{0,63}$")
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class Tracer(Protocol):
    """Jedyny kontrakt widoczny dla `turns.py`; implementacje nie rzucają wyjątków."""

    def begin_turn(self, conversation: Conversation, text: str) -> None: ...
    def end_turn(self, classification: Classification, reply: Any) -> None: ...
    def score(
        self, conversation_id: str, name: str, value: float, comment: str | None = None
    ) -> None:
        """Interfejs dla symulatora EVAL-02: ocena rozmowy po jej zakończeniu."""
        ...

    def wrap_classifier(self, classifier: IntentClassifier) -> IntentClassifier: ...
    def wrap_knowledge(self, knowledge: KnowledgeClient) -> KnowledgeClient: ...


@dataclass
class Span:
    name: str
    kind: str  # span | generation
    start: float
    duration_s: float = 0.0
    input: Any = None
    output: Any = None
    metadata: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    model: str | None = None
    cost_usd: Decimal | None = None


@dataclass
class TurnRecord:
    conversation: Conversation
    text: str
    start: float
    perf_start: float
    spans: list[Span] = field(default_factory=list)


_current: ContextVar[TurnRecord | None] = ContextVar("bot_core_turn_record", default=None)


@contextmanager
def trace_stage(name: str, **metadata: Any) -> Iterator[Span | None]:
    """Mierzy etap bieżącej tury; poza turą lub przy wyłączonym tracerze nic nie robi."""
    record = _current.get()
    if record is None:
        yield None
        return
    span = Span(name=name, kind="span", start=time.time(), metadata=dict(metadata))
    began = time.perf_counter()
    try:
        yield span
    except BaseException as error:
        span.error = type(error).__name__  # tylko nazwa klasy, nigdy treść wyjątku
        raise
    finally:
        span.duration_s = time.perf_counter() - began
        record.spans.append(span)


def record_tool_call(name: str, status: str, duration_s: float) -> None:
    """Punkt dla CORE-06: wywołanie narzędzia mock-banku, wyłącznie nazwa, status i czas."""
    record = _current.get()
    if record is not None:
        record.spans.append(
            Span(
                name=f"tool:{name}",
                kind="span",
                start=time.time() - duration_s,
                duration_s=duration_s,
                metadata={"status": status},
            )
        )


class NullTracer:
    def begin_turn(self, conversation: Conversation, text: str) -> None:
        return None

    def end_turn(self, classification: Classification, reply: Any) -> None:
        return None

    def score(
        self, conversation_id: str, name: str, value: float, comment: str | None = None
    ) -> None:
        return None

    def wrap_classifier(self, classifier: IntentClassifier) -> IntentClassifier:
        return classifier

    def wrap_knowledge(self, knowledge: KnowledgeClient) -> KnowledgeClient:
        return knowledge


def prompt_version(prompt: str) -> str:
    return hashlib.sha256(prompt.encode()).hexdigest()[:12]


class _TracedClassifier:
    def __init__(self, inner: IntentClassifier, version: str) -> None:
        self._inner = inner
        self._version = version

    def classify(self, text: str) -> Classification:
        record = _current.get()
        began = time.perf_counter()
        started = time.time()
        error: str | None = None
        result: Classification | None = None
        try:
            result = self._inner.classify(text)
            return result
        except BaseException as exc:
            error = type(exc).__name__
            raise
        finally:
            if record is not None:
                record.spans.append(
                    _classify_span(started, began, text, result, error, self._version)
                )


def _classify_span(
    started: float,
    began: float,
    text: str,
    result: Classification | None,
    error: str | None,
    version: str,
) -> Span:
    span = Span(
        name="classify",
        kind="generation",
        start=started,
        duration_s=time.perf_counter() - began,
        input=text,
        error=error,
        model=openrouter.MODEL,
        metadata={"prompt_version": version},
    )
    if result is not None:
        span.cost_usd = result.cost_usd
        span.output = {
            "intent": result.intent,
            "intents": list(result.intents) or [result.intent],
            "confidence": result.confidence,
            "clarification_needed": result.clarification_needed,
            "slot_names": sorted(result.slots),
        }
    return span


class _TracedKnowledge:
    def __init__(self, inner: KnowledgeClient) -> None:
        self._inner = inner

    async def search(
        self, query: str, *, groups: list[str], top_k: int, trace_id: str
    ) -> SearchResult:
        with trace_stage("knowledge", groups=groups, top_k=top_k) as span:
            if span is not None:
                span.input = query
            result = await self._inner.search(query, groups=groups, top_k=top_k, trace_id=trace_id)
            if span is not None:
                span.metadata.update(status=result.status, ragger_trace_id=result.ragger_trace_id)
                span.output = {"doc_ids": [hit.doc_id for hit in result.hits]}
            return result


class LangfuseTracer(NullTracer):
    def __init__(
        self,
        public_key: str,
        secret_key: str,
        host: str,
        *,
        environment: str = "local",
        version: str = "",
        transport: httpx.BaseTransport | None = None,
        queue_size: int = 500,
    ) -> None:
        self._secrets = (public_key, secret_key)
        self._auth = httpx.BasicAuth(public_key, secret_key)
        self._url = host.rstrip("/") + "/api/public/ingestion"
        self._environment = environment
        self._version = version
        self._transport = transport
        self._queue: queue.Queue[str] = queue.Queue(maxsize=queue_size)
        self._worker: threading.Thread | None = None
        self._lock = threading.Lock()

    # --- kontrakt Tracer -----------------------------------------------------
    def begin_turn(self, conversation: Conversation, text: str) -> None:
        _current.set(TurnRecord(conversation, text, time.time(), time.perf_counter()))

    def end_turn(self, classification: Classification, reply: Any) -> None:
        record = _current.get()
        _current.set(None)
        if record is None:
            return
        try:
            self._submit(self._turn_events(record, classification, reply))
        except Exception:
            logger.warning("langfuse trace build failed", extra={"stage": "tracing"})

    def score(
        self, conversation_id: str, name: str, value: float, comment: str | None = None
    ) -> None:
        try:
            if not _SCORE_NAME.match(name) or isinstance(value, bool) or not math.isfinite(value):
                raise ValueError
            body: dict[str, Any] = {
                "id": uuid.uuid4().hex,
                "traceId": conversation_id,
                "name": name,
                "value": float(value),
                "dataType": "NUMERIC",
                "environment": self._environment,
            }
            if comment:
                body["comment"] = redact(comment)
            self._submit([self._event("score-create", body)])
        except Exception:
            logger.warning("langfuse score rejected", extra={"stage": "tracing"})

    def wrap_classifier(self, classifier: IntentClassifier) -> IntentClassifier:
        return _TracedClassifier(classifier, self._version)

    def wrap_knowledge(self, knowledge: KnowledgeClient) -> KnowledgeClient:
        return _TracedKnowledge(knowledge)

    def flush(self) -> None:
        """Czeka na opróżnienie kolejki (testy, zamknięcie procesu)."""
        self._queue.join()

    # --- budowa zdarzeń -------------------------------------------------------
    def _turn_events(
        self, record: TurnRecord, classification: Classification, reply: Any
    ) -> list[dict[str, Any]]:
        conversation = record.conversation
        trace_id = conversation.conversation_id
        turn_id = uuid.uuid4().hex
        end = record.start + (time.perf_counter() - record.perf_start)
        spans = sorted(record.spans, key=lambda s: s.start)
        answer = " ".join(reply.sentences)
        spans.append(
            Span(
                name="router",
                kind="span",
                start=end,
                output={"route": classification.route, "intent": classification.intent},
            )
        )
        spans.append(
            Span(
                name="respond",
                kind="span",
                start=end,
                output=answer,
                metadata={
                    "sentences": len(reply.sentences),
                    "citations": len(reply.citations),
                    "end_conversation": reply.end_conversation,
                },
            )
        )
        events = [
            self._event(
                "trace-create",
                {
                    "id": trace_id,
                    "name": "conversation",
                    "sessionId": trace_id,
                    "environment": self._environment,
                    "tags": [conversation.channel],
                    "metadata": {
                        "channel": conversation.channel,
                        "persona_id": conversation.persona_id,
                        "profile_id": conversation.profile_id,
                    },
                },
            ),
            self._event(
                "span-create",
                {
                    "id": turn_id,
                    "traceId": trace_id,
                    "name": "turn",
                    "startTime": _iso(record.start),
                    "endTime": _iso(end),
                    "input": record.text,
                    "output": answer,
                    "environment": self._environment,
                    "metadata": {
                        "intent": classification.intent,
                        "route": classification.route,
                        "confidence": classification.confidence,
                    },
                },
            ),
        ]
        for span in spans:
            body: dict[str, Any] = {
                "id": uuid.uuid4().hex,
                "traceId": trace_id,
                "parentObservationId": turn_id,
                "name": span.name,
                "startTime": _iso(span.start),
                "endTime": _iso(span.start + span.duration_s),
                "environment": self._environment,
                "metadata": span.metadata,
            }
            if span.input is not None:
                body["input"] = span.input
            if span.output is not None:
                body["output"] = span.output
            if span.error:
                body["level"] = "ERROR"
                body["statusMessage"] = span.error
            if span.kind == "generation":
                body["model"] = span.model
                if span.cost_usd is not None:
                    body["costDetails"] = {"total": float(span.cost_usd)}
            events.append(self._event(f"{span.kind}-create", body))
        return events

    def _event(self, kind: str, body: dict[str, Any]) -> dict[str, Any]:
        clean = dict(body)
        for key in ("input", "output", "metadata", "comment", "statusMessage"):
            if key in clean:
                clean[key] = redact_value(clean[key])
        return {
            "id": uuid.uuid4().hex,
            "type": kind,
            "timestamp": _iso(time.time()),
            "body": clean,
        }

    # --- wysyłka w tle --------------------------------------------------------
    def _submit(self, events: list[dict[str, Any]]) -> None:
        payload = json.dumps({"batch": events}, default=str)
        # Ostatnia zapora: klucze Langfuse nie mogą wyjść w treści.
        if any(secret and secret in payload for secret in self._secrets):
            logger.warning("langfuse batch dropped: secret in payload", extra={"stage": "tracing"})
            return
        self._ensure_worker()
        try:
            self._queue.put_nowait(payload)
        except queue.Full:
            logger.warning("langfuse queue full, batch dropped", extra={"stage": "tracing"})

    def _ensure_worker(self) -> None:
        with self._lock:
            if self._worker is None:
                self._worker = threading.Thread(
                    target=self._run, name="langfuse-sender", daemon=True
                )
                self._worker.start()

    def _run(self) -> None:
        with httpx.Client(
            timeout=2.0,
            transport=self._transport,
            follow_redirects=False,
            trust_env=False,
            auth=self._auth,
        ) as client:
            while True:
                item = self._queue.get()
                try:
                    client.post(
                        self._url,
                        content=item,
                        headers={"Content-Type": "application/json"},
                    ).raise_for_status()
                except Exception:
                    # Bez treści błędu: może zawierać URL/nagłówki. Rozmowa toczy się dalej.
                    logger.warning("langfuse send failed", extra={"stage": "tracing"})
                finally:
                    self._queue.task_done()


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, UTC).isoformat(timespec="milliseconds")


def langfuse_enabled(settings: Settings) -> bool:
    """True gdy klucze i host pozwalają na wysyłkę (jak create_tracer)."""
    public = settings.langfuse_public_key.get_secret_value()
    secret = settings.langfuse_secret_key.get_secret_value()
    if not public or not secret:
        return False
    parsed = urlparse(settings.langfuse_host)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    if parsed.scheme == "http" and parsed.hostname not in _LOCAL_HOSTS:
        return False
    return True


def langfuse_trace_url(settings: Settings, conversation_id: str) -> str | None:
    """Link do trace'a w UI Langfuse; `trace_id` = `conversation_id` (EVAL-04)."""
    if not conversation_id.strip() or not langfuse_enabled(settings):
        return None
    host = settings.langfuse_host.rstrip("/")
    return f"{host}/trace/{conversation_id}"


def create_tracer(
    settings: Settings,
    prompt: str,
    *,
    transport: httpx.BaseTransport | None = None,
) -> Tracer:
    """Bez kluczy lub z hostem bez TLS poza localhostem zwraca tracer wyłączony."""
    if not langfuse_enabled(settings):
        public = settings.langfuse_public_key.get_secret_value()
        secret = settings.langfuse_secret_key.get_secret_value()
        if public and secret:
            parsed = urlparse(settings.langfuse_host)
            if parsed.scheme not in ("http", "https") or not parsed.hostname:
                logger.warning("langfuse disabled: invalid host", extra={"stage": "tracing"})
            elif parsed.scheme == "http" and parsed.hostname not in _LOCAL_HOSTS:
                logger.warning(
                    "langfuse disabled: http only for localhost", extra={"stage": "tracing"}
                )
        return NullTracer()
    return LangfuseTracer(
        settings.langfuse_public_key.get_secret_value(),
        settings.langfuse_secret_key.get_secret_value(),
        settings.langfuse_host,
        environment=settings.environment,
        version=prompt_version(prompt),
        transport=transport,
    )


__all__ = [
    "LangfuseTracer",
    "NullTracer",
    "Tracer",
    "create_tracer",
    "langfuse_enabled",
    "langfuse_trace_url",
    "prompt_version",
    "record_tool_call",
    "trace_stage",
]
