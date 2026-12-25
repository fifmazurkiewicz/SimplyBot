"""Ślad tury dla zakładki Debug (D-105): lokalnie przy rozmowie, tylko admin.

Bez wysyłki na zewnątrz. PII jak w widoku rozmów (D-83); sekrety w JSON maskowane.
"""

from __future__ import annotations

import contextvars
import re
from dataclasses import dataclass, field
from typing import Any, Literal, cast

from bot_core.classifier import Classification
from bot_core.conversations import Conversation
from bot_core.knowledge import DECISION_THRESHOLD
from bot_core.persona.masking import redact_pii
from bot_core.spans import llm_timings, observation
from bot_core.tracing import prompt_version

_SECRET_KEY = re.compile(
    r"(api[_-]?key|authorization|auth|token|password|secret|bearer|cookie)",
    re.IGNORECASE,
)
_MASK = "***"
# Liczniki, nie sekrety: tylko liczby pod dokładnie tymi kluczami (D-142).
_TOKEN_COUNTERS = frozenset(
    {"output_tokens", "tokens_per_s", "prompt_tokens", "cached_tokens", "cache_write_tokens"}
)

_current: contextvars.ContextVar[TurnDebugCollector | None] = contextvars.ContextVar(
    "turn_debug_collector", default=None
)


def get_collector() -> TurnDebugCollector | None:
    return _current.get()


def set_collector(
    collector: TurnDebugCollector | None,
) -> contextvars.Token[TurnDebugCollector | None]:
    llm_timings.set(collector.llm if collector is not None else None)
    return _current.set(collector)


def reset_collector(token: contextvars.Token[TurnDebugCollector | None]) -> None:
    _current.reset(token)
    llm_timings.set(None)


_REJECTED_KEYS = ("decision_rejected", "gemini_decisions_rejected")


def _find_rejected(raw: dict[str, Any]) -> Any:
    containers = [raw]
    if isinstance(raw.get("trace"), dict):
        containers.append(raw["trace"])
    for container in containers:
        for key in _REJECTED_KEYS:
            if container.get(key) is not None:
                return container[key]
    return None


def normalize_ragger_stages(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalizuje pola debug zgodne z kontraktem Raggera 2.0.0."""
    timings_raw = raw.get("timings_ms")
    timings = dict(timings_raw) if isinstance(timings_raw, dict) else {}
    return {"timings_ms": timings, "decision_rejected": _find_rejected(raw)}


def decision_check(raw: dict[str, Any] | None) -> dict[str, Any] | None:
    """Czy filtr Decisions Raggera naprawdę ocenił zwrócone dokumenty."""
    if raw is None:
        return None
    results = [row for row in raw.get("results") or [] if isinstance(row, dict)]
    scored = sum(1 for row in results if (row.get("stages") or {}).get("gemini_decisions"))
    if "gemini_decisions_skipped" in (raw.get("degraded") or []):
        status = "skipped"  # błąd/timeout: Ragger przepuścił kandydatów bez oceny
    elif not results:
        status = "no_documents"
    elif scored < len(results):
        status = "unverified"  # etap wyłączony albo bez oceny części dokumentów
    else:
        status = "verified"
    return {
        "threshold_sent": DECISION_THRESHOLD,
        "status": status,
        "documents_passed": len(results),
        "documents_unverified": len(results) - scored if status != "skipped" else len(results),
    }


def mask_secrets(value: Any) -> Any:
    """Rekurencyjnie maskuje wartości pod kluczami wyglądającymi na sekrety."""
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for key, item in value.items():
            if key in _TOKEN_COUNTERS and isinstance(item, int):
                out[key] = item
            elif _SECRET_KEY.search(str(key)):
                out[str(key)] = _MASK if item not in (None, "") else item
            else:
                out[str(key)] = mask_secrets(item)
        return out
    if isinstance(value, list):
        return [mask_secrets(item) for item in value]
    if isinstance(value, tuple):
        return [mask_secrets(item) for item in value]
    if isinstance(value, str):
        return redact_pii(value, keep_urls=True)
    return value


def dialog_state_snapshot(conversation: Conversation) -> dict[str, Any]:
    """Czyta stan dialogu bez jego zmiany (pending z #211 przez getattr)."""
    pending = getattr(conversation, "pending_clarification", None)
    pending_payload: dict[str, Any] | None = None
    if pending is not None:
        pending_payload = {
            "question": redact_pii(str(getattr(pending, "question", "") or "")),
            "bot_text": redact_pii(str(getattr(pending, "bot_text", "") or "")),
        }
    return {
        "product_id": conversation.product_id,
        "pending_clarification": pending_payload,
        "misunderstanding_count": conversation.misunderstanding_count,
        "profile_id": conversation.profile_id,
        "channel": conversation.channel,
    }


def outcome_reason(
    *,
    classification: Classification | None,
    clarification_needed: bool,
    citations: bool,
    knowledge_answer: dict[str, Any] | None,
    escalation_reason: str | None,
    guardrail: str | None = None,
    failure_reason: str | None = None,
) -> str:
    if failure_reason is not None:
        return f"technical:{failure_reason}"
    if guardrail is not None:
        return f"guardrail:{guardrail}"
    if escalation_reason is not None:
        return f"escalation:{escalation_reason}"
    if clarification_needed or (knowledge_answer or {}).get("needs_clarification"):
        return "clarify"
    if citations:
        return "answer_with_citation"
    if knowledge_answer is not None or (classification and classification.route == "knowledge"):
        return "abstain"
    if classification is not None and classification.route == "action":
        return "action"
    if classification is not None and classification.route == "meta":
        return "meta"
    return "response"


def safe_headers() -> dict[str, str]:
    """Nagłówki żądania Raggera bez sekretów (wartości zawsze zamaskowane)."""
    return {
        "Accept": "application/json",
        "Authorization": f"Bearer {_MASK}",
        "X-API-Key": _MASK,
    }


@dataclass
class TurnDebugCollector:
    """Zbiera dane jednej tury; `as_dict()` oddaje payload gotowy do zapisu/API."""

    user_text: str
    dialog_state: dict[str, Any]
    prompts: list[dict[str, Any]] = field(default_factory=list)
    classifier_input: dict[str, Any] | None = None
    classifier_output: dict[str, Any] | None = None
    ragger: dict[str, Any] | None = None
    # D-110: pytanie klienta (zredagowane) → przepisanie → zapytanie do Raggera.
    query_rewrite: dict[str, Any] | None = None
    bank_actions: list[dict[str, Any]] = field(default_factory=list)
    outcome: dict[str, Any] | None = None
    # D-106: skąd produkt sesji i co klient wymienił (stan PO rozpoznaniu wzmianek w tej turze).
    product: dict[str, Any] | None = None
    turn_total_ms: int | None = None
    # = trace_id tury w Langfuse i klucz filtra w Logach.
    request_id: str | None = None
    # Czasy per etap (ms), limit tury i etap, który go przekroczył; bez treści rozmowy.
    timing: dict[str, Any] | None = None
    # TTFT / czas / tokeny wywołań LLM per etap (wypełnia `spans.record_llm_timing`).
    llm: dict[str, dict[str, int | None]] = field(default_factory=dict)
    # Sekcja `answer`: czemu bot odpowiedział/odmówił (kategoria + surowy wynik modelu).
    answer: dict[str, Any] | None = None

    def set_answer(self, trace: dict[str, Any] | None) -> None:
        self.answer = trace

    def finalize_answer(
        self,
        *,
        reason: str,
        failure_reason: str | None,
        clarify_reason: str | None,
    ) -> None:
        """Domyka sekcję `answer` także gdy odpowiadający nie wrócił (timeout, brak trafień)."""
        trace: dict[str, Any] | None = dict(self.answer) if self.answer else None
        ragger = self.ragger or {}
        response = ragger.get("response") if isinstance(ragger.get("response"), dict) else None
        if trace is None:
            if failure_reason is not None:
                kind = "timeout" if failure_reason.startswith("timeout") else "provider_error"
                trace = {"abstain_reason": kind, "detail": failure_reason}
            elif reason == "clarify":
                trace = {"abstain_reason": "clarify", "detail": clarify_reason}
            elif response is not None and not response.get("hits"):
                trace = {"abstain_reason": "no_hits", "detail": response.get("status")}
            elif reason == "abstain":
                trace = {"abstain_reason": "unknown", "detail": None}
            else:
                return  # tura bez odpowiadającego (akcja, small talk, eskalacja)
        category = trace.get("abstain_reason")
        trace["outcome"] = (
            "answered" if reason == "answer_with_citation" and category is None else "abstained"
        )
        if category == "clarify":
            trace["outcome"] = "clarify"
        self.answer = trace

    def set_timing(
        self,
        *,
        stages: dict[str, int | None],
        turn_limit_ms: int | None,
        timeout_stage: str | None,
    ) -> None:
        self.timing = {
            "stages": stages,
            "llm": dict(self.llm),
            "turn_limit_ms": turn_limit_ms,
            "timeout_stage": timeout_stage,
        }

    def add_prompt(
        self,
        *,
        kind: Literal["classifier", "answerer"],
        text: str,
        prompt_id: str | None = None,
        profile_id: str | None = None,
    ) -> None:
        version = prompt_version(text)
        self.prompts.append(
            {
                "kind": kind,
                "prompt_id": prompt_id or f"{kind}:{version}",
                "version": version,
                "profile_id": profile_id,
                "text": redact_pii(text),
            }
        )

    def set_classifier(
        self,
        *,
        message: str,
        classification: Classification,
    ) -> None:
        self.classifier_input = {
            "message": redact_pii(message),
            "dialog_state": self.dialog_state,
        }
        self.classifier_output = {
            "intent": classification.intent,
            "intents": list(classification.intents) or [classification.intent],
            "confidence": classification.confidence,
            "route": classification.route,
            "slots": mask_secrets(dict(classification.slots)),
            "clarification_needed": classification.clarification_needed,
            "model_failure": classification.failure,
            "low_confidence": classification.low_confidence,
            "search_query": (
                redact_pii(classification.search_query) if classification.search_query else None
            ),
        }

    def set_ragger_request(
        self,
        *,
        endpoint: str,
        query: str,
        groups: list[str],
        top_k: int,
    ) -> None:
        self.ragger = {
            "request": {
                "endpoint": endpoint,
                "query": redact_pii(query),
                "groups": list(groups),
                "top_k": top_k,
                "decision_threshold": DECISION_THRESHOLD,
                "headers": safe_headers(),
            },
            "response": None,
            "latency_ms": None,
            "budget_exceeded": False,
            "error": None,
            "timeout": False,
        }

    def set_query_rewrite(
        self,
        *,
        original: str,
        rewrite: str | None,
        latency_ms: int | None,
        fallback: bool,
        fallback_reason: str | None,
        query: str | None,
        model: str | None,
        reasoning_effort: str | None = None,
    ) -> None:
        self.query_rewrite = {
            "original": redact_pii(original),
            "rewrite": redact_pii(rewrite) if rewrite else None,
            "latency_ms": latency_ms,
            "fallback": fallback,
            "fallback_reason": fallback_reason,
            "query": redact_pii(query) if query else None,
            "model": model,
            "reasoning_effort": reasoning_effort,
        }

    def set_ragger_response(
        self,
        *,
        raw: dict[str, Any] | None,
        hits: list[dict[str, Any]],
        status: str,
        latency_ms: int | None,
        timeout: bool = False,
        budget_exceeded: bool = False,
        error: str | None = None,
    ) -> None:
        if self.ragger is None:
            self.ragger = {
                "request": None,
                "response": None,
                "latency_ms": None,
                "budget_exceeded": False,
                "error": None,
                "timeout": False,
            }
        stages = normalize_ragger_stages(raw) if raw is not None else None
        raw_view = None
        if raw is not None:
            raw_view = dict(raw)
            if stages is not None and isinstance(raw.get("timings_ms"), dict):
                raw_view["timings_ms"] = stages["timings_ms"]
        self.ragger["response"] = {
            "status": status,
            "hits": hits,
            "decision": decision_check(raw),
            "stages": mask_secrets(stages) if stages is not None else None,
            "raw": mask_secrets(raw_view) if raw_view is not None else None,
        }
        self.ragger["latency_ms"] = latency_ms
        self.ragger["timeout"] = timeout
        self.ragger["budget_exceeded"] = budget_exceeded
        self.ragger["error"] = error

    def set_ragger_filtered_hits(self, hits: list[dict[str, Any]]) -> None:
        """Wynik po lokalnych prefer_detail/product; bez treści dokumentów."""
        if self.ragger is None or not isinstance(self.ragger.get("response"), dict):
            return
        self.ragger["response"]["filtered_hits"] = hits

    def add_bank_action(
        self,
        *,
        tool: str,
        ok: bool,
        phase: str | None = None,
        error_code: str | None = None,
    ) -> None:
        # Bez body / danych kart / sald — tylko metadane wywołania.
        self.bank_actions.append(
            {
                "tool": tool,
                "phase": phase,
                "ok": ok,
                "error_code": error_code,
            }
        )

    def set_product(
        self,
        *,
        session_product_id: str | None,
        source: dict[str, Any] | None,
        mentioned: list[str],
        hint: str | None,
        answered_pending: bool,
    ) -> None:
        self.product = {
            "session_product_id": session_product_id,
            "source": source,
            "mentioned": mentioned,
            "hint": hint,
            "answered_pending": answered_pending,
        }

    def set_outcome(
        self,
        *,
        reason: str,
        final_text: str,
        intent: str | None,
        clarify_reason: str | None = None,
    ) -> None:
        self.outcome = {
            "reason": reason,
            "final_text": redact_pii(final_text, keep_urls=True),
            "intent": intent,
            "clarify_reason": clarify_reason,
        }

    def as_dict(self) -> dict[str, Any]:
        payload = {
            "prompts": self.prompts,
            "classifier": {
                "input": self.classifier_input,
                "output": self.classifier_output,
            },
            "query_rewrite": self.query_rewrite,
            "ragger": self.ragger,
            "bank_actions": self.bank_actions,
            "outcome": self.outcome,
            "product": self.product,
            "turn_total_ms": self.turn_total_ms,
            "request_id": self.request_id,
            "timing": self.timing,
            "answer": self.answer,
            "dialog_state": self.dialog_state,
        }
        return cast(dict[str, Any], mask_secrets(payload))


class RecordingBankClient:
    """Proxy BankClient: zapisuje metadane wywołań do aktywnego collectora."""

    def __init__(self, inner: Any) -> None:
        self._inner = inner

    async def call_tool(
        self,
        name: str,
        *,
        conversation_id: str,
        persona_id: str,
        body: dict[str, Any] | None = None,
        phase: str | None = None,
    ) -> Any:
        with observation(f"tool:{name}", input=body, phase=phase) as span:
            result = await self._inner.call_tool(
                name,
                conversation_id=conversation_id,
                persona_id=persona_id,
                body=body,
                phase=phase,
            )
            if span is not None:
                span.output = {
                    "ok": result.ok,
                    "data": getattr(result, "data", None),
                    "error": getattr(result, "error", None),
                }
        collector = get_collector()
        if collector is not None:
            error_code = None
            if getattr(result, "error", None):
                error_code = str(result.error.get("code", "error"))
            collector.add_bank_action(
                tool=name, ok=bool(result.ok), phase=phase, error_code=error_code
            )
        return result

    async def get_confirmation(
        self,
        confirmation_id: str,
        *,
        conversation_id: str,
        persona_id: str,
    ) -> Any:
        result = await self._inner.get_confirmation(
            confirmation_id,
            conversation_id=conversation_id,
            persona_id=persona_id,
        )
        collector = get_collector()
        if collector is not None:
            error_code = None
            if getattr(result, "error", None):
                error_code = str(result.error.get("code", "error"))
            collector.add_bank_action(
                tool="get_confirmation",
                ok=bool(result.ok),
                error_code=error_code,
            )
        return result
