"""Przebieg jednej tury: klasyfikacja → (wiedza) → zdania, z budżetem latencji (ADR 0001 §5)."""

import asyncio
import logging
import uuid
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from typing import Literal

from bot_core import responder
from bot_core.classifier import Classification, IntentClassifier
from bot_core.config import Settings
from bot_core.conversations import Conversation
from bot_core.flows import FlowEngine
from bot_core.knowledge import Hit, KnowledgeClient, SearchResult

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
    # Minimalny hook CORE-06: kontynuacja aktywnego flow (start robi router / start_flow).
    if deps.flow_engine is not None:
        try:
            continued = await deps.flow_engine.continue_flow(conversation, text)
        except Exception:
            logger.exception("flow continue failed", extra={"stage": "flow"})
            continued = None
        if continued is not None:
            for sentence in continued.sentences:
                yield TurnEvent("sentence", text=sentence)
            yield TurnEvent(
                "final",
                classification=Classification(intent=continued.intent, route=continued.route),
                end_conversation=continued.end_conversation,
            )
            conversation.ended = continued.end_conversation
            return

    classification = FALLBACK
    work: asyncio.Future[responder.Reply] | None = None
    try:
        classification = deps.classifier.classify(text)
        if classification.route == "meta":
            reply = responder.meta(classification.intent)
        else:
            work = asyncio.ensure_future(_answer_from_knowledge(classification, deps))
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


async def _answer_from_knowledge(classification: Classification, deps: TurnDeps) -> responder.Reply:
    query = classification.search_query or ""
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
