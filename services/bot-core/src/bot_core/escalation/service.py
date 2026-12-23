"""Wykonanie eskalacji: clear flow, odpowiedź, zapis zgłoszenia."""

from __future__ import annotations

from typing import Any

from bot_core import responder
from bot_core.classifier import Classification
from bot_core.conversations import CitationRef, Conversation
from bot_core.escalation.store import EscalationStore
from bot_core.flows import FlowEngine
from bot_core.knowledge import Hit
from bot_core.persona.masking import redact_for_search, redact_pii
from bot_core.router import RoutedReply


def redact_utterance(text: str) -> str:
    """Redakcja PII w turach i transkrypcie zgłoszenia."""
    return redact_for_search(text)


def record_user(
    conversation: Conversation, text: str, *, latency_ms: dict[str, int] | None = None
) -> None:
    redacted = redact_utterance(text)
    conversation.append_turn("user", redacted)
    conversation.add_stored_turn("user", redacted, latency_ms=latency_ms)


def join_reply(sentences: list[str]) -> str:
    """Treść tury bota: zdania w akapicie, każde „Źródło: …” w osobnej linii."""
    text = ""
    for sentence in sentences:
        separator = "\n" if sentence.startswith("Źródło: ") else " "
        text = f"{text}{separator}{sentence}" if text else sentence
    return text


def record_bot(
    conversation: Conversation,
    sentences: tuple[str, ...] | list[str],
    *,
    intent: str | None = None,
    citations: tuple[Hit, ...] | list[Hit] = (),
    ragger_response: dict[str, Any] | None = None,
    knowledge_answer: dict[str, Any] | None = None,
    latency_ms: dict[str, int] | None = None,
    debug_trace: dict[str, Any] | None = None,
) -> None:
    redacted = [redact_pii(sentence, keep_urls=True) for sentence in sentences]
    for sentence in redacted:
        conversation.append_turn("bot", sentence)
    conversation.add_stored_turn(
        "bot",
        join_reply(redacted),
        intent=intent,
        citations=tuple(CitationRef.from_hit(hit) for hit in citations),
        ragger_response=ragger_response,
        knowledge_answer=knowledge_answer,
        latency_ms=latency_ms,
        debug_trace=debug_trace,
    )


def summarize(reason: str, conversation: Conversation) -> str:
    return (
        f"Eskalacja ({reason}); kanał={conversation.channel}; "
        f"persona={conversation.persona_id}; tur={len(conversation.transcript)}."
    )


async def escalate(
    conversation: Conversation,
    reason: str,
    *,
    classification: Classification,
    escalation_store: EscalationStore,
    flow_engine: FlowEngine | None,
    latency_ms: dict[str, int] | None = None,
) -> RoutedReply:
    """Kończy rozmowę, czyści flow bez commit, zapisuje zgłoszenie (D-46).

    Idempotentne gdy rozmowa już ended (REV-01): bez drugiego zgłoszenia.
    """
    if flow_engine is not None:
        flow_engine.store.clear(conversation.conversation_id)
    reply = responder.escalation(reason)
    async with conversation._escalate_lock:
        if conversation.ended:
            # Bez drugiego ticketu / zapisu tur; ta sama treść eskalacji dla klienta.
            return RoutedReply(
                sentences=tuple(reply.sentences),
                classification=Classification(intent=classification.intent, route="escalation"),
                end_conversation=True,
                escalation_reason=reason,
            )
        record_bot(
            conversation, reply.sentences, intent=classification.intent, latency_ms=latency_ms
        )
        escalation_store.create(
            conversation_id=conversation.conversation_id,
            reason=reason,
            summary=summarize(reason, conversation),
            transcript=list(conversation.transcript),
            channel=conversation.channel,
            persona_id=conversation.persona_id,
        )
        conversation.mark_ended(True)
        return RoutedReply(
            sentences=tuple(reply.sentences),
            classification=Classification(intent=classification.intent, route="escalation"),
            end_conversation=True,
            escalation_reason=reason,
        )
