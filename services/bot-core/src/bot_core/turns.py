"""Przebieg jednej tury: router (CORE-05) + eskalacja (CORE-09) + budżet latencji."""

import asyncio
import logging
import uuid
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from typing import Literal

from bot_core import responder, router
from bot_core.classifier import Classification, IntentClassifier
from bot_core.config import Settings
from bot_core.conversations import Conversation
from bot_core.escalation.policy import detect_escalation, is_hard_interrupt
from bot_core.escalation.service import escalate, record_bot, record_user, summarize
from bot_core.escalation.store import EscalationStore
from bot_core.flows import FlowEngine
from bot_core.knowledge import Hit, KnowledgeClient, SearchResult
from bot_core.persona.masking import redact_for_search

logger = logging.getLogger(__name__)

KNOWLEDGE_GROUPS = ["simplybot"]  # D-62
TOP_K = 3
# Gdy klasyfikacja się nie powiodła: bez trasy wiedzy i bez akcji.
FALLBACK = Classification(intent="unclassified", route="meta")


@dataclass(frozen=True)
class TurnEvent:
    kind: Literal["sentence", "filler", "final"]
    text: str | None = None
    classification: Classification | None = None
    citations: tuple[Hit, ...] = ()
    end_conversation: bool = False
    escalation_reason: str | None = None


@dataclass(frozen=True)
class TurnDeps:
    settings: Settings
    classifier: IntentClassifier
    knowledge: KnowledgeClient
    escalation_store: EscalationStore
    flow_engine: FlowEngine | None = None


async def run_turn(
    conversation: Conversation, text: str, deps: TurnDeps
) -> AsyncGenerator[TurnEvent]:
    """Zawsze kończy się zdarzeniem `final`, także po nieoczekiwanym błędzie (ADR 0001 §2)."""
    record_user(conversation, text)

    active_flow = (
        deps.flow_engine is not None
        and deps.flow_engine.store.get(conversation.conversation_id) is not None
    )
    if active_flow and deps.flow_engine is not None:
        # CORE-09: twarde sygnały eskalacji wygrywają z aktywnym flow (bez commit).
        peek = FALLBACK
        try:
            peek = deps.classifier.classify(text)
        except Exception:
            logger.exception("classify failed during flow peek", extra={"stage": "classify"})
        if is_hard_interrupt(peek):
            signal = detect_escalation(
                peek, misunderstanding_count=conversation.misunderstanding_count
            )
            reason = signal.reason if signal is not None else peek.intent
            routed = escalate(
                conversation,
                reason,
                classification=peek,
                escalation_store=deps.escalation_store,
                flow_engine=deps.flow_engine,
            )
            async for event in _emit(routed):
                yield event
            return

    if deps.flow_engine is not None:
        continued = await router.continue_active_flow(conversation, text, deps.flow_engine)
        if continued is not None:
            record_bot(conversation, continued.sentences)
            async for event in _emit(continued):
                yield event
            conversation.ended = continued.end_conversation
            return

    classification = FALLBACK
    work: asyncio.Future[responder.Reply] | None = None
    try:
        classification = deps.classifier.classify(text)

        # Fail-closed: polityka eskalacji zawsze (REV-002); store jest wymagany w TurnDeps.
        signal = detect_escalation(
            classification, misunderstanding_count=conversation.misunderstanding_count
        )
        if signal is not None:
            routed = escalate(
                conversation,
                signal.reason,
                classification=classification,
                escalation_store=deps.escalation_store,
                flow_engine=deps.flow_engine,
            )
            async for event in _emit(routed):
                yield event
            return

        if classification.intent == "unclear":
            conversation.misunderstanding_count += 1
            reply = responder.clarify_unclear()
            record_bot(conversation, reply.sentences)
            for sentence in reply.sentences:
                yield TurnEvent("sentence", text=sentence)
            yield TurnEvent(
                "final",
                classification=classification,
                citations=(),
                end_conversation=False,
            )
            return

        conversation.misunderstanding_count = 0

        routed = await router.dispatch(conversation, classification, flow_engine=deps.flow_engine)
        if not routed.needs_knowledge:
            record_bot(conversation, routed.sentences)
            if routed.end_conversation and routed.escalation_reason:
                deps.escalation_store.create(
                    conversation_id=conversation.conversation_id,
                    reason=routed.escalation_reason,
                    summary=summarize(routed.escalation_reason, conversation),
                    transcript=list(conversation.transcript),
                    channel=conversation.channel,
                    persona_id=conversation.persona_id,
                )
            conversation.ended = routed.end_conversation
            async for event in _emit(routed):
                yield event
            return

        # REV-02/04: bez search_query — dopytanie, nigdy surowy tekst użytkownika.
        query = _safe_search_query(classification)
        if query is None:
            reply = responder.clarify_search()
            record_bot(conversation, reply.sentences)
            for sentence in reply.sentences:
                yield TurnEvent("sentence", text=sentence)
            conversation.ended = reply.end_conversation
            yield TurnEvent(
                "final",
                classification=classification,
                citations=(),
                end_conversation=reply.end_conversation,
            )
            return

        work = asyncio.ensure_future(_answer_from_knowledge(query, deps))
        done, _ = await asyncio.wait({work}, timeout=deps.settings.filler_after_s)
        if not done:
            yield TurnEvent("filler", text=responder.FILLER)
        remaining = deps.settings.timeout_first_sentence_s - deps.settings.filler_after_s
        try:
            reply = await asyncio.wait_for(work, timeout=remaining)
        except TimeoutError:
            logger.warning("first sentence budget exceeded", extra={"stage": "generate"})
            reply = responder.technical_problem()
    except Exception:
        logger.exception("turn failed", extra={"stage": "turn"})
        reply = responder.technical_problem()
    finally:
        # Klient się rozłączył albo budżet minął: nie zostawiamy wyszukiwania w tle.
        if work is not None and not work.done():
            work.cancel()

    record_bot(conversation, reply.sentences)
    for sentence in reply.sentences:
        yield TurnEvent("sentence", text=sentence)
    conversation.ended = reply.end_conversation
    yield TurnEvent(
        "final",
        classification=classification,
        citations=tuple(reply.citations),
        end_conversation=reply.end_conversation,
    )


async def _emit(routed: router.RoutedReply) -> AsyncGenerator[TurnEvent]:
    for sentence in routed.sentences:
        yield TurnEvent("sentence", text=sentence)
    yield TurnEvent(
        "final",
        classification=routed.classification,
        citations=routed.citations,
        end_conversation=routed.end_conversation,
        escalation_reason=routed.escalation_reason,
    )


def _safe_search_query(classification: Classification) -> str | None:
    """Tylko search_query z klasyfikatora, po redakcji PII; brak → None (dopytanie)."""
    raw = classification.search_query
    if raw is None:
        return None
    stripped = raw.strip()
    if not stripped:
        return None
    return redact_for_search(stripped)


async def _answer_from_knowledge(query: str, deps: TurnDeps) -> responder.Reply:
    try:
        result = await asyncio.wait_for(
            deps.knowledge.search(
                query, groups=KNOWLEDGE_GROUPS, top_k=TOP_K, trace_id=uuid.uuid4().hex
            ),
            timeout=deps.settings.timeout_knowledge_s,
        )
    except TimeoutError:
        logger.warning("knowledge search timed out", extra={"stage": "ragger_search"})
        result = SearchResult(status="unavailable")
    except Exception:
        # Awaria klienta wiedzy nie może przerwać rozmowy; treść wypowiedzi nie trafia do logu.
        logger.exception("knowledge search failed", extra={"stage": "ragger_search"})
        result = SearchResult(status="unavailable")
    return responder.from_knowledge(result)
