"""Przebieg jednej tury: router (CORE-05) + budżet latencji (ADR 0001 §5)."""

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
    flow_engine: FlowEngine | None = None


async def run_turn(
    conversation: Conversation, text: str, deps: TurnDeps
) -> AsyncGenerator[TurnEvent]:
    """Zawsze kończy się zdarzeniem `final`, także po nieoczekiwanym błędzie (ADR 0001 §2)."""
    if deps.flow_engine is not None:
        continued = await router.continue_active_flow(conversation, text, deps.flow_engine)
        if continued is not None:
            async for event in _emit(continued):
                yield event
            conversation.ended = continued.end_conversation
            return

    classification = FALLBACK
    work: asyncio.Future[responder.Reply] | None = None
    try:
        classification = deps.classifier.classify(text)
        # TODO(CORE-02): lista intencji, confidence, slots, needs_clarify — patrz router.dispatch
        routed = await router.dispatch(conversation, classification, flow_engine=deps.flow_engine)
        if not routed.needs_knowledge:
            async for event in _emit(routed):
                yield event
            conversation.ended = routed.end_conversation
            return

        # REV-02/04: bez search_query — dopytanie, nigdy surowy tekst użytkownika.
        query = _safe_search_query(classification)
        if query is None:
            reply = responder.clarify_search()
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
