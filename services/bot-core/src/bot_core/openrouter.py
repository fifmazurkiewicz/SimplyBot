"""One OpenRouter request (retry only if reasoning is rejected); no provider bodies in logs."""

import hashlib
import json
import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Protocol

import httpx

from bot_core.persona.masking import redact_for_search
from bot_core.spans import Span, observation, record_llm_result, record_llm_timing

logger = logging.getLogger(__name__)

MODEL = "google/gemini-3.8-flash"
MAX_TOKENS = 1024
# Ogólne modele działają bez rozumowania. Gemini 3.8 Flash nie pozwala go wyłączyć
# (`effort: none`, `enabled: false`, `max_tokens: 0` → HTTP 400); `minimal` = 0 tokenów rozumowania.
REASONING_EFFORT = "minimal"
# Rewrite (D-110) używa google/gemini-3.5-flash-lite: OpenRouter oznacza jego rozumowanie jako
# `mandatory` (nie da się go wyłączyć), a najniższy dozwolony poziom to `minimal` (= domyślny).
# Wywołanie podaje poziom jawnie, żeby nie zależeć od domyślnego ustawienia dostawcy.
# USD / million tokens (list price). Caps use list * margin (REV-04).
INPUT_PRICE = Decimal("0.825")
OUTPUT_PRICE = Decimal("4.125")
DEFAULT_PRICE_MARGIN = Decimal("1.2")


_SPAN_NAMES = {
    "classify_intents": "classify_llm",
    "rewrite_query": "rewrite_llm",
    "answer_knowledge": "answer_llm",
}


ContentCallback = Callable[[str, int], None]  # (kawałek treści, ms od startu)


class OpenRouterError(RuntimeError):
    """Sanitized failure safe to display; never includes provider/input text.

    `status` i `detail` (D-148) to diagnostyka tylko dla Debug/Langfuse/logu — nie dla klienta:
    `detail` = „openrouter 402: insufficient credits” + skrócony komunikat dostawcy.
    """

    def __init__(
        self, message: str, *, status: int | None = None, detail: str | None = None
    ) -> None:
        super().__init__(message)
        self.status = status
        self.detail = detail or message


class OpenRouterTimeout(OpenRouterError):
    """Dostawca nie odpowiedział w limicie czasu (osobny powód od błędu HTTP/sieci)."""

    def __init__(self, message: str) -> None:
        super().__init__(message, detail="timeout")


_PROVIDER_MESSAGE_MAX = 200
_STATUS_CATEGORY = {
    400: "bad request",
    401: "unauthorized",
    402: "insufficient credits",
    403: "forbidden",
    404: "not found",
    408: "request timeout",
    429: "rate limited",
}


def _error_detail(response: httpx.Response, api_key: str) -> str:
    """„openrouter <status>: <kategoria>[ — komunikat ≤200 zn.]”; bez nagłówków i klucza API."""
    status = response.status_code
    category = "server error" if status >= 500 else _STATUS_CATEGORY.get(status, "request rejected")
    detail = f"openrouter {status}: {category}"
    try:
        raw = response.json().get("error", {}).get("message", "")
    except (ValueError, AttributeError, TypeError):
        raw = ""
    message = " ".join(str(raw).split())
    if api_key:
        message = message.replace(api_key, "[redacted]")
    message = redact_for_search(message)[:_PROVIDER_MESSAGE_MAX]
    return f"{detail} — {message}" if message else detail


class Budget(Protocol):
    def reserve(self, amount: Decimal) -> None: ...
    def settle(self, cost: Decimal) -> None: ...


class ProcessSpendBudget:
    """In-process spend guard for online OpenRouter calls (CORE-02 REV-03)."""

    def __init__(self, limit: Decimal) -> None:
        if not limit.is_finite() or limit <= 0:
            raise ValueError("spend limit must be positive")
        self.limit = limit
        self._lock = threading.Lock()
        self._spent = Decimal("0")
        self._held = Decimal("0")
        self._local = threading.local()

    def reserve(self, amount: Decimal) -> None:
        if not amount.is_finite() or amount < 0:
            raise OpenRouterError("invalid reservation")
        with self._lock:
            if self._spent + self._held + amount > self.limit:
                raise OpenRouterError("spend limit exceeded")
            self._held += amount
        self._local.amount = amount

    def settle(self, cost: Decimal) -> None:
        amount = getattr(self._local, "amount", None)
        if amount is None:
            raise OpenRouterError("missing reservation")
        with self._lock:
            self._held -= amount
            self._spent += cost
        self._local.amount = None

    def release(self) -> None:
        """Błąd/timeout bez odpowiedzi dostawcy: rezerwacja wraca do puli (koszt 0)."""
        amount = getattr(self._local, "amount", None)
        if amount is None:
            return
        with self._lock:
            self._held -= amount
        self._local.amount = None


def release_reservation(budget: object | None) -> None:
    """Zwalnia rezerwację budżetu, jeśli budżet to obsługuje (best-effort, nie rzuca)."""
    release = getattr(budget, "release", None)
    if callable(release):
        release()


@dataclass(frozen=True)
class Completion:
    arguments: dict[str, Any]
    cost_usd: Decimal | None


class OpenRouterClient:
    def __init__(
        self,
        api_key: str,
        *,
        timeout: float = 2.0,
        transport: httpx.BaseTransport | None = None,
        budget: Budget | None = None,
        input_price_cap: Decimal | None = None,
        output_price_cap: Decimal | None = None,
    ) -> None:
        self._api_key = api_key
        self.timeout = timeout
        self.transport = transport
        self.budget = budget
        margin = DEFAULT_PRICE_MARGIN
        self.input_price_cap = (
            input_price_cap if input_price_cap is not None else INPUT_PRICE * margin
        )
        self.output_price_cap = (
            output_price_cap if output_price_cap is not None else OUTPUT_PRICE * margin
        )

    def _post(
        self,
        client: httpx.Client,
        body: dict[str, Any],
        started: float,
        limit_s: float,
        on_content: ContentCallback | None = None,
    ) -> tuple[Any, int | None]:
        """(odpowiedź w kształcie bez streamingu, TTFT w ms albo None)."""
        with client.stream(
            "POST",
            "https://openrouter.ai/api/v1/chat/completions",
            json=body,
            headers={"Authorization": f"Bearer {self._api_key}"},
        ) as response:
            if not response.is_success:
                response.read()  # treść błędu potrzebna do tagów i retry bez `reasoning`
                response.raise_for_status()
            if "text/event-stream" not in response.headers.get("content-type", ""):
                response.read()
                return response.json(), None
            return _read_stream(response, started, limit_s, on_content)

    def complete(
        self,
        text: str,
        schema: dict[str, Any],
        prompt: str,
        *,
        tool_name: str = "classify_intents",
        model: str | None = None,
        timeout: float | None = None,
        keep_urls: bool = False,
        keep_contacts: bool = False,
        max_tokens: int = MAX_TOKENS,
        reasoning_effort: str | None = REASONING_EFFORT,
        response_format: bool = False,
        on_content: ContentCallback | None = None,
        marks: dict[str, int] | None = None,
        cache_system: bool = False,
    ) -> Completion:
        """Jedno wywołanie LLM; w turze z Langfuse zostaje jako generation.

        `response_format` zamiast wymuszonego tool calla prosi o JSON zgodny ze schematem
        w treści; `on_content(kawałek, ms)` dostaje treść w miarę napływu (streaming zdań),
        a `marks` — znaczniki czasu dopisane przez wywołującego (np. pierwsze zdanie).
        `cache_system` (D-149): `prompt` jest stały i idzie do cache u dostawcy.
        """
        name = _SPAN_NAMES.get(tool_name, tool_name)
        with observation(name, generation=True) as span:
            try:
                return self._complete(
                    text,
                    schema,
                    prompt,
                    tool_name=tool_name,
                    model=model,
                    timeout=timeout,
                    keep_urls=keep_urls,
                    keep_contacts=keep_contacts,
                    max_tokens=max_tokens,
                    reasoning_effort=reasoning_effort,
                    response_format=response_format,
                    on_content=on_content,
                    marks=marks,
                    cache_system=cache_system,
                    span=span,
                )
            except OpenRouterError as error:
                # D-148: przyczyna dla Debug/Langfuse i logu (WARNING z kategorią), nie dla klienta.
                if span is not None:
                    span.metadata["error_detail"] = error.detail
                logger.warning(
                    "OpenRouter call failed: %s",
                    error.detail,
                    extra={"stage": name, "failure_reason": error.detail[:64]},
                )
                raise

    def _complete(
        self,
        text: str,
        schema: dict[str, Any],
        prompt: str,
        *,
        tool_name: str = "classify_intents",
        model: str | None = None,
        timeout: float | None = None,
        keep_urls: bool = False,
        keep_contacts: bool = False,
        max_tokens: int = MAX_TOKENS,
        reasoning_effort: str | None = REASONING_EFFORT,
        response_format: bool = False,
        on_content: ContentCallback | None = None,
        marks: dict[str, int] | None = None,
        cache_system: bool = False,
        span: Span | None = None,
    ) -> Completion:
        if not self._api_key:
            raise OpenRouterError("missing API key")
        # ADR 0001 §3: utterance reaches the LLM only after PII redaction (REV-01).
        # D-149: breakpoint na końcu stałego promptu systemowego (Gemini przez OpenRouter).
        system: str | list[dict[str, object]] = prompt
        if cache_system:
            system = [{"type": "text", "text": prompt, "cache_control": {"type": "ephemeral"}}]
        body = {
            "model": model or MODEL,
            "messages": [
                {"role": "system", "content": system},
                {
                    "role": "user",
                    "content": redact_for_search(
                        text, keep_urls=keep_urls, keep_contacts=keep_contacts
                    ),
                },
            ],
            **(
                {
                    "response_format": {
                        "type": "json_schema",
                        "json_schema": {"name": tool_name, "strict": True, "schema": schema},
                    }
                }
                if response_format
                else {
                    "tools": [
                        {
                            "type": "function",
                            "function": {
                                "name": tool_name,
                                "description": "Return the structured result",
                                "strict": True,
                                "parameters": schema,
                            },
                        }
                    ],
                    "tool_choice": {"type": "function", "function": {"name": tool_name}},
                }
            ),
            "temperature": 0,
            "max_tokens": max_tokens,
            # TTFT; przy `on_content` także streaming zdań. Walidacja całości jest na końcu.
            "stream": True,
            "provider": {
                "require_parameters": True,
                "allow_fallbacks": False,
                "max_price": {
                    "prompt": float(self.input_price_cap),
                    "completion": float(self.output_price_cap),
                    "request": 0,
                },
            },
        }
        if cache_system:
            # Sticky routing: bez `session_id` OpenRouter kluczuje też po pierwszej wiadomości
            # użytkownika, więc każde pytanie mogłoby trafić na inny endpoint (inny cache).
            # D-150: model w skrócie — ten sam prompt na innym modelu to inny endpoint/cache.
            digest = hashlib.sha256(f"{body['model']}\n{prompt}".encode()).hexdigest()[:16]
            body["session_id"] = f"{tool_name}-{digest}"
        if reasoning_effort is not None:
            body["reasoning"] = {"effort": reasoning_effort}
        if span is not None:
            span.input, span.model = body["messages"], str(body["model"])
            span.metadata["reasoning_effort"] = reasoning_effort
        if self.budget is not None:
            # UTF-8 bytes upper-bound ordinary text tokens; 1024 extra tokens cover
            # provider chat/tool framing. Reservation uses the same caps as max_price.
            token_bound = len(json.dumps(body, ensure_ascii=False).encode()) + 1024
            reserve = (
                token_bound * self.input_price_cap + max_tokens * self.output_price_cap
            ) / 1_000_000
            self.budget.reserve(reserve)
        limit_s = timeout if timeout is not None else self.timeout
        try:
            with httpx.Client(
                timeout=httpx.Timeout(limit_s, connect=min(limit_s, 1.0)),
                transport=self.transport,
                follow_redirects=False,
                trust_env=False,
            ) as client:
                started = time.perf_counter()
                try:
                    data, ttft_ms = self._post(client, body, started, limit_s, on_content)
                except httpx.HTTPStatusError as error:
                    if error.response.status_code != 400 or not _rejects_reasoning(error.response):
                        raise
                    # Model odrzucił pole reasoning: jednorazowy retry bez niego, tura nie pada.
                    logger.warning("OpenRouter rejected reasoning parameter; retrying without it")
                    body.pop("reasoning", None)
                    if span is not None:
                        span.metadata["reasoning_effort"] = "rejected_retried_without"
                    data, ttft_ms = self._post(client, body, started, limit_s, on_content)
                total_ms = int((time.perf_counter() - started) * 1000)
        except OpenRouterError:
            release_reservation(self.budget)
            raise
        except httpx.HTTPStatusError as error:
            release_reservation(self.budget)
            # Only fixed technical tags from an allowlist, never provider message/body.
            hints: list[str] = []
            try:
                message = str(error.response.json().get("error", {}).get("message", "")).lower()
                hints = [
                    tag
                    for tag in (
                        "reasoning",
                        "effort",
                        "max_tokens",
                        "strict",
                        "schema",
                        "tools",
                        "credit",
                        "model",
                        "parameters",
                        "endpoints",
                    )
                    if tag in message
                ]
            except (ValueError, AttributeError, TypeError):
                pass
            raise OpenRouterError(
                f"OpenRouter HTTP {error.response.status_code}; tags={','.join(hints)}",
                status=error.response.status_code,
                detail=_error_detail(error.response, self._api_key),
            ) from None
        except httpx.TimeoutException:
            release_reservation(self.budget)
            raise OpenRouterTimeout("OpenRouter request failed: timeout") from None
        except (httpx.HTTPError, ValueError):
            release_reservation(self.budget)
            raise OpenRouterError(
                "OpenRouter request failed", detail="openrouter: network or stream error"
            ) from None
        cost = usage_cost(data)
        record_llm_result(span, data, cost)
        record_llm_timing(
            span,
            _SPAN_NAMES.get(tool_name, tool_name),
            data,
            total_ms=total_ms,
            ttft_ms=ttft_ms,
            sent_at=started,
            extra=marks,
        )
        if self.budget is not None:
            if cost is None:
                raise OpenRouterError("missing usage cost; evaluation stopped")
            self.budget.settle(cost)
        try:
            choice = data["choices"][0]
            if choice["finish_reason"] not in ("tool_calls", "stop"):
                raise ValueError
            if response_format:
                arguments = json.loads(
                    choice["message"]["content"], object_pairs_hook=unique_object
                )
            else:
                calls = choice["message"]["tool_calls"]
                if len(calls) != 1 or calls[0]["type"] != "function":
                    raise ValueError
                function = calls[0]["function"]
                if function["name"] != tool_name:
                    raise ValueError
                arguments = json.loads(function["arguments"], object_pairs_hook=unique_object)
            if not isinstance(arguments, dict):
                raise ValueError
        except (KeyError, IndexError, TypeError, ValueError):
            raise OpenRouterError("invalid tool response") from None
        return Completion(arguments, cost)


def _read_stream(
    response: httpx.Response,
    started: float,
    limit_s: float,
    on_content: ContentCallback | None = None,
) -> tuple[dict[str, Any], int | None]:
    """Składa SSE OpenRoutera w odpowiedź bez streamingu; urwany lub błędny strumień rzuca."""
    data: dict[str, Any] = {}
    calls: dict[int, dict[str, Any]] = {}
    content: list[str] = []
    finish_reason: str | None = None
    ttft_ms: int | None = None
    for line in response.iter_lines():
        # Keepalive OpenRoutera zeruje timeout odczytu, więc limit liczymy dla całości.
        if time.perf_counter() - started > limit_s:
            raise httpx.ReadTimeout("stream deadline exceeded")
        if not line.startswith("data:"):
            continue  # pusta linia albo komentarz `: OPENROUTER PROCESSING`
        payload = line[5:].strip()
        if payload == "[DONE]":
            message = {"tool_calls": [calls[i] for i in sorted(calls)], "content": "".join(content)}
            data["choices"] = [{"finish_reason": finish_reason, "message": message}]
            return data, ttft_ms
        try:
            chunk = json.loads(payload)
            if chunk.get("error"):
                raise ValueError("provider error in stream")
            for key in ("model", "usage"):
                if chunk.get(key):
                    data[key] = chunk[key]
            for choice in chunk.get("choices") or []:
                finish_reason = choice.get("finish_reason") or finish_reason
                delta = choice.get("delta") or {}
                if ttft_ms is None and any(
                    delta.get(key) for key in ("content", "reasoning", "tool_calls")
                ):
                    ttft_ms = int((time.perf_counter() - started) * 1000)
                piece = delta.get("content")
                if isinstance(piece, str) and piece:
                    content.append(piece)
                    if on_content is not None:
                        on_content(piece, int((time.perf_counter() - started) * 1000))
                for part in delta.get("tool_calls") or []:
                    call = calls.setdefault(
                        part.get("index", 0),
                        {"type": "function", "function": {"name": "", "arguments": ""}},
                    )
                    call["type"] = part.get("type") or call["type"]
                    function = part.get("function") or {}
                    call["function"]["name"] = function.get("name") or call["function"]["name"]
                    call["function"]["arguments"] += function.get("arguments") or ""
        except (AttributeError, TypeError) as error:
            raise ValueError("invalid stream chunk") from error
    raise ValueError("truncated stream")


def _rejects_reasoning(response: httpx.Response) -> bool:
    try:
        return "reasoning" in str(response.json().get("error", {}).get("message", "")).lower()
    except (ValueError, AttributeError, TypeError):
        return False


def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def usage_cost(data: Any) -> Decimal | None:
    try:
        raw = data["usage"]["cost"]
        if isinstance(raw, bool) or not isinstance(raw, (int, float, str)):
            return None
        cost = Decimal(str(raw))
        return cost if cost.is_finite() and cost >= 0 else None
    except (KeyError, TypeError, InvalidOperation):
        return None


def price_caps(margin: Decimal) -> tuple[Decimal, Decimal]:
    if not margin.is_finite() or margin < 1:
        raise ValueError("price margin must be >= 1")
    return INPUT_PRICE * margin, OUTPUT_PRICE * margin
