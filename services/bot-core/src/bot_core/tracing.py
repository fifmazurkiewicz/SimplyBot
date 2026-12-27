"""Ślady tur w Langfuse przez OTLP/HTTP (EVAL-04, D-131).

Jeden trace na turę (czat i głos): `trace_id` = `X-Request-Id` tury (ten sam dostaje Ragger),
`session_id` = `conversation_id`, `user_id` = konto. Aplikacja nie jest produkcyjna, więc
treść idzie w całości (pytania, odpowiedzi, prompty, wyniki Raggera); wycinane są wyłącznie
sekrety. Bez `LANGFUSE_*` nic nie jest wysyłane, a awaria Langfuse nie psuje rozmowy.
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
from typing import Any, Protocol
from urllib.parse import urlparse

import httpx
import logbuffer

from bot_core.classifier import Classification, IntentClassifier
from bot_core.config import Settings
from bot_core.conversations import Conversation
from bot_core.knowledge import KnowledgeClient, SearchResult
from bot_core.persona.masking import contains_secret, mask_secrets
from bot_core.spans import (
    Span,
    TurnRecord,
    current_turn,
    observation,
    parent_span,
    record_llm_result,
    ttft_metrics,
)

logger = logging.getLogger(__name__)

_SCORE_NAME = re.compile(r"^[a-z][a-z0-9_.-]{0,63}$")
_TRACE_ID = re.compile(r"^[0-9a-f]{32}$")
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
_MAX_CONTENT_CHARS = 200_000
_HIDDEN = "[wypowiedź z sekretem ukryta]"


class Tracer(Protocol):
    """Kontrakt widoczny dla `turns.py`; implementacje nie rzucają wyjątków."""

    def begin_turn(self, conversation: Conversation, text: str) -> None: ...
    def end_turn(self, classification: Classification, reply: Any) -> None: ...
    def abort_turn(self) -> None:
        """Domyka ślad tury przerwanej (rozłączenie, błąd); po `end_turn` nic nie robi."""
        ...

    def shutdown(self, timeout_s: float) -> None: ...

    def speech(self, conversation: Conversation, role: str, text: str) -> None:
        """Wypowiedź z Gemini Live (STT klienta lub TTS bota), poza turą bot-core."""
        ...

    def tts_timing(
        self, conversation: Conversation, request_id: str, latency: dict[str, int]
    ) -> None:
        """Czasy TTS z bramki głosowej, dosłane po turze."""
        ...

    def score(
        self, conversation_id: str, name: str, value: float, comment: str | None = None
    ) -> None:
        """Interfejs dla symulatora EVAL-02: ocena rozmowy (sesji) po jej zakończeniu."""
        ...

    def wrap_classifier(self, classifier: IntentClassifier) -> IntentClassifier: ...
    def wrap_knowledge(self, knowledge: KnowledgeClient) -> KnowledgeClient: ...


class NullTracer:
    def abort_turn(self) -> None:
        return None

    def shutdown(self, timeout_s: float) -> None:
        return None

    def begin_turn(self, conversation: Conversation, text: str) -> None:
        return None

    def end_turn(self, classification: Classification, reply: Any) -> None:
        return None

    def speech(self, conversation: Conversation, role: str, text: str) -> None:
        return None

    def tts_timing(
        self, conversation: Conversation, request_id: str, latency: dict[str, int]
    ) -> None:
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
        with observation("classify", input=text, prompt_version=self._version) as span:
            result = self._inner.classify(text)
            if span is not None:
                span.output = {
                    "intent": result.intent,
                    "intents": list(result.intents) or [result.intent],
                    "route": result.route,
                    "confidence": result.confidence,
                    "clarification_needed": result.clarification_needed,
                    "slots": result.slots,
                    "search_query": result.search_query,
                }
            return result


class _TracedKnowledge:
    def __init__(self, inner: KnowledgeClient) -> None:
        self._inner = inner

    async def search(
        self, query: str, *, groups: list[str], top_k: int, trace_id: str
    ) -> SearchResult:
        with observation(
            "ragger_search", input={"query": query, "groups": groups, "top_k": top_k}
        ) as span:
            result = await self._inner.search(query, groups=groups, top_k=top_k, trace_id=trace_id)
            if span is not None:
                span.metadata.update(status=result.status, ragger_trace_id=result.ragger_trace_id)
                span.output = result.raw_response or {
                    "hits": [
                        {"doc_id": h.doc_id, "title": h.title, "text": h.text, "score": h.score}
                        for h in result.hits
                    ]
                }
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
        logbuffer.register_secrets(self._secrets)
        self._auth = httpx.BasicAuth(public_key, secret_key)
        self._host = host.rstrip("/")
        self._environment = environment
        self._version = version
        self._transport = transport
        self._queue: queue.Queue[tuple[str, str]] = queue.Queue(maxsize=queue_size)
        self._worker: threading.Thread | None = None
        self._lock = threading.Lock()

    # --- kontrakt Tracer -----------------------------------------------------
    def begin_turn(self, conversation: Conversation, text: str) -> None:
        request_id = logbuffer.current().get("request_id") or logbuffer.new_request_id()
        trace_id = request_id if _TRACE_ID.match(request_id) else uuid.uuid4().hex
        root = Span(name="turn", input=_utterance(text))
        parent_span.set(None)
        current_turn.set(TurnRecord(conversation, text, trace_id, request_id, root))

    def abort_turn(self) -> None:
        record = current_turn.get()
        current_turn.set(None)
        if record is None:
            return
        try:
            record.root.error = "turn aborted"
            self._finish(record)
        except Exception:
            logger.warning("langfuse trace build failed", extra={"stage": "tracing"})

    def _finish(self, record: TurnRecord) -> None:
        record.root.end_ns = record.root.end_ns or time.time_ns()
        spans = list(record.spans)
        for span in spans:
            if not span.end_ns:  # wątek LLM przeżył limit tury
                span.end_ns = record.root.end_ns
                span.error = span.error or "unfinished"
        self._send_spans(record, [record.root, *spans, *_client_spans(record)])

    def end_turn(self, classification: Classification, reply: Any) -> None:
        record = current_turn.get()
        current_turn.set(None)
        if record is None:
            return
        try:
            root = record.root
            root.end_ns = time.time_ns()
            root.output = " ".join(reply.sentences)
            root.metadata = {
                "intent": classification.intent,
                "route": classification.route,
                "confidence": classification.confidence,
                "citations": [c.title for c in reply.citations],
                "end_conversation": reply.end_conversation,
                "knowledge_answer": getattr(reply, "knowledge_answer", None),
                **ttft_metrics(),
            }
            self._finish(record)
            self._turn_scores(record.trace_id, ttft_metrics())
        except Exception:
            logger.warning("langfuse trace build failed", extra={"stage": "tracing"})

    def _turn_scores(self, trace_id: str, values: dict[str, int | None]) -> None:
        """Liczbowe oceny trace'a: Langfuse filtruje i agreguje je bez parsowania metadanych."""
        for name, value in values.items():
            if value is not None:
                self._submit(
                    "/api/public/scores",
                    {
                        "id": f"{trace_id}-{name}",
                        "traceId": trace_id,
                        "name": name,
                        "value": value,
                        "dataType": "NUMERIC",
                        "environment": self._environment,
                    },
                )

    def speech(self, conversation: Conversation, role: str, text: str) -> None:
        try:
            request_id = logbuffer.current().get("request_id") or logbuffer.new_request_id()
            trace_id = uuid.uuid4().hex
            root = Span(name="stt" if role == "user" else "tts", end_ns=time.time_ns())
            if role == "user":
                root.input = _utterance(text)
            else:
                root.output = text
            self._send_spans(TurnRecord(conversation, text, trace_id, request_id, root), [root])
        except Exception:
            logger.warning("langfuse speech trace failed", extra={"stage": "tracing"})

    def tts_timing(
        self, conversation: Conversation, request_id: str, latency: dict[str, int]
    ) -> None:
        """Czasy TTS z bramki przychodzą po turze: osobny span w trace'ie tej tury."""
        try:
            if not _TRACE_ID.match(request_id):
                return
            now = time.time_ns()
            root = Span(name="turn")
            start = now - latency.get("tts_ms", 0) * 1_000_000
            span = Span(name="tts", start_ns=start, end_ns=now, metadata=dict(latency))
            self._send_spans(TurnRecord(conversation, "", request_id, request_id, root), [span])
        except Exception:
            logger.warning("langfuse tts trace failed", extra={"stage": "tracing"})

    def score(
        self, conversation_id: str, name: str, value: float, comment: str | None = None
    ) -> None:
        try:
            if not _SCORE_NAME.match(name) or isinstance(value, bool) or not math.isfinite(value):
                raise ValueError
            body: dict[str, Any] = {
                "id": uuid.uuid4().hex,
                "sessionId": conversation_id,
                "name": name,
                "value": float(value),
                "dataType": "NUMERIC",
                "environment": self._environment,
            }
            if comment:
                body["comment"] = _clean(comment)
            self._submit("/api/public/scores", body)
        except Exception:
            logger.warning("langfuse score rejected", extra={"stage": "tracing"})

    def wrap_classifier(self, classifier: IntentClassifier) -> IntentClassifier:
        return _TracedClassifier(classifier, self._version)

    def wrap_knowledge(self, knowledge: KnowledgeClient) -> KnowledgeClient:
        return _TracedKnowledge(knowledge)

    def flush(self) -> None:
        """Czeka na opróżnienie kolejki (testy, zamknięcie procesu)."""
        self._queue.join()

    def shutdown(self, timeout_s: float) -> None:
        deadline = time.monotonic() + timeout_s
        while self._queue.unfinished_tasks and time.monotonic() < deadline:
            time.sleep(0.05)

    # --- OTLP ----------------------------------------------------------------
    def _send_spans(self, record: TurnRecord, spans: list[Span]) -> None:
        conversation = record.conversation
        tags = [f"channel:{conversation.channel}", f"doc_group:{conversation.doc_group}"]
        if conversation.voice_mode:
            tags.append(f"voice_mode:{conversation.voice_mode}")
        # Atrybuty trace'a powtarzane na każdym spanie (wymóg Langfuse v4, jak w Raggerze).
        common = {
            "langfuse.environment": self._environment,
            "langfuse.trace.name": record.root.name,
            "langfuse.session.id": conversation.conversation_id,
            "langfuse.user.id": conversation.owner_account_id,
            "langfuse.trace.tags": tags,
            "langfuse.trace.metadata.conversation_id": conversation.conversation_id,
            "langfuse.trace.metadata.request_id": record.request_id,
            "langfuse.trace.metadata.channel": conversation.channel,
            "langfuse.trace.metadata.persona_id": conversation.persona_id,
            "langfuse.trace.metadata.profile_id": conversation.profile_id,
        }
        payload = {
            "resourceSpans": [
                {
                    "resource": {"attributes": [_attribute("service.name", "simplybot")]},
                    "scopeSpans": [
                        {
                            "scope": {"name": "bot-core"},
                            "spans": [_otlp(span, record, common) for span in spans],
                        }
                    ],
                }
            ]
        }
        self._submit("/api/public/otel/v1/traces", payload)

    # --- wysyłka w tle --------------------------------------------------------
    def _submit(self, path: str, body: dict[str, Any]) -> None:
        payload = json.dumps(body, ensure_ascii=False, default=str)
        # Ostatnia zapora: klucze Langfuse nie mogą wyjść w treści.
        if any(secret and secret in payload for secret in self._secrets):
            logger.warning("langfuse batch dropped: secret in payload", extra={"stage": "tracing"})
            return
        self._ensure_worker()
        try:
            self._queue.put_nowait((path, payload))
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
            timeout=5.0,
            transport=self._transport,
            follow_redirects=False,
            trust_env=False,
            auth=self._auth,
        ) as client:
            while True:
                path, payload = self._queue.get()
                try:
                    response = client.post(
                        self._host + path,
                        content=payload.encode(),
                        headers={
                            "Content-Type": "application/json",
                            "x-langfuse-ingestion-version": "4",
                        },
                    )
                    response.raise_for_status()
                    body = response.json() if path.endswith("/traces") and response.content else {}
                    if int(body.get("partialSuccess", {}).get("rejectedSpans", 0)):
                        raise ValueError("rejected spans")
                except Exception:
                    # Bez treści błędu: może zawierać URL/nagłówki. Rozmowa toczy się dalej.
                    logger.warning("langfuse send failed", extra={"stage": "tracing"})
                finally:
                    self._queue.task_done()


def _client_spans(record: TurnRecord) -> list[Span]:
    """STT/TTS mierzy bramka głosowa i przesyła z turą; dostajemy sam czas."""
    latency: dict[str, int] = {}
    for turn in reversed(record.conversation.turns):
        if turn.role == "user":
            latency = turn.latency_ms or {}
            break
    spans = []
    for name in ("stt", "tts"):
        if isinstance(ms := latency.get(f"{name}_ms"), int):
            end = record.root.start_ns
            spans.append(
                Span(
                    name=name,
                    parent_id=record.root.span_id,
                    start_ns=end - ms * 1_000_000,
                    end_ns=end,
                    metadata={"latency_ms": ms},
                )
            )
    return spans


def _utterance(text: str) -> str:
    """Wypowiedź z dyktowanym PIN-em, CVV lub numerem karty nie wychodzi w ogóle."""
    return _HIDDEN if contains_secret(text) else text


def _clean(value: Any) -> Any:
    """Pełna treść; wycinane są tylko sekrety."""
    return _masked(logbuffer.scrub(value, max_text=_MAX_CONTENT_CHARS, max_depth=12))


def _masked(value: Any) -> Any:
    if isinstance(value, str):
        return mask_secrets(value)
    if isinstance(value, dict):
        return {key: _masked(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_masked(item) for item in value]
    return value


def _text(value: Any) -> str:
    cleaned = _clean(value)
    if isinstance(cleaned, str):
        return cleaned
    return json.dumps(cleaned, ensure_ascii=False, default=str)


def _attribute(key: str, value: Any) -> dict[str, Any]:
    if isinstance(value, list):
        items = [{"stringValue": str(item)} for item in value]
        return {"key": key, "value": {"arrayValue": {"values": items}}}
    return {"key": key, "value": {"stringValue": str(value)}}


def _otlp(span: Span, record: TurnRecord, common: dict[str, Any]) -> dict[str, Any]:
    values: dict[str, Any] = {
        **common,
        "langfuse.observation.type": span.kind,
        "langfuse.observation.model.name": span.model,
    }
    if span.input is not None:
        values["langfuse.observation.input"] = _text(span.input)
    if span.output is not None:
        values["langfuse.observation.output"] = _text(span.output)
    if span is record.root:
        values["langfuse.trace.input"] = values.get("langfuse.observation.input")
        values["langfuse.trace.output"] = values.get("langfuse.observation.output")
    if span.error:
        values["langfuse.observation.level"] = "ERROR"
        values["langfuse.observation.status_message"] = span.error
    if span.usage:
        values["langfuse.observation.usage_details"] = json.dumps(span.usage)
    if span.cost_usd is not None:
        values["langfuse.observation.cost_details"] = json.dumps({"total": float(span.cost_usd)})
    for key, value in dict(span.metadata).items():
        if value is not None:
            values[f"langfuse.observation.metadata.{key}"] = _text(value)
    body: dict[str, Any] = {
        "traceId": record.trace_id,
        "spanId": span.span_id,
        "name": span.name,
        "startTimeUnixNano": str(span.start_ns),
        "endTimeUnixNano": str(span.end_ns or span.start_ns),
        "attributes": [_attribute(k, v) for k, v in values.items() if v is not None],
    }
    if span.parent_id:
        body["parentSpanId"] = span.parent_id
    return body


def langfuse_enabled(settings: Settings) -> bool:
    """True gdy klucze i host pozwalają na wysyłkę (jak create_tracer)."""
    public = settings.langfuse_public_key.get_secret_value()
    secret = settings.langfuse_secret_key.get_secret_value()
    if not public or not secret:
        return False
    parsed = urlparse(settings.langfuse_host)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    return not (parsed.scheme == "http" and parsed.hostname not in _LOCAL_HOSTS)


def langfuse_trace_url(settings: Settings, trace_id: str | None) -> str | None:
    """Link do trace'a tury w UI Langfuse (`trace_id` = `X-Request-Id` tury)."""
    if not trace_id or not _TRACE_ID.match(trace_id) or not langfuse_enabled(settings):
        return None
    return f"{settings.langfuse_host.rstrip('/')}/trace/{trace_id}"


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
    "Span",
    "Tracer",
    "create_tracer",
    "langfuse_enabled",
    "langfuse_trace_url",
    "observation",
    "prompt_version",
    "record_llm_result",
]
