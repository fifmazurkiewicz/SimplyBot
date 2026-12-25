"""Router dialogu CORE-05: Classification.route → flow / wiedza / meta / eskalacja.

Aktywny flow ma pierwszeństwo przed nową klasyfikacją (D-04), z wyjątkiem
twardych sygnałów CORE-09 (fraud / anger / route=escalation): `turns.run_turn`
przerywa flow bez commit przed `continue_active_flow`.
Ragger tylko przy `knowledge` (D-84).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from bot_core import responder
from bot_core.classifier import Classification
from bot_core.conversations import Conversation
from bot_core.flows import FlowEngine
from bot_core.knowledge import Hit

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RoutedReply:
    """Wynik trasy synchronicznej (flow / meta / eskalacja) albo sygnał knowledge."""

    sentences: tuple[str, ...]
    classification: Classification
    citations: tuple[Hit, ...] = ()
    end_conversation: bool = False
    escalation_reason: str | None = None
    # True → caller pobiera wiedzę z budżetem latencji (filler / timeout).
    needs_knowledge: bool = False
    knowledge_answer: dict[str, Any] | None = None


async def continue_active_flow(
    conversation: Conversation, text: str, flow_engine: FlowEngine
) -> RoutedReply | None:
    """Gdy jest aktywny flow — kontynuuj bez classify (pierwszeństwo)."""
    try:
        continued = await flow_engine.continue_flow(conversation, text)
    except Exception:
        # Nie połykaj → classify: użytkownik dostaje bezpieczną odpowiedź (CORE-06 IND-REV-07).
        # REV-05 / VR-02: nie zostawiaj aktywnego stanu w store.
        logger.exception("flow continue failed", extra={"stage": "flow"})
        flow_engine.store.clear(conversation.conversation_id)
        reply = responder.technical_problem(reason="flow_continue")
        return RoutedReply(
            sentences=tuple(reply.sentences),
            classification=Classification(intent="unclassified", route="meta"),
            end_conversation=reply.end_conversation,
            knowledge_answer=reply.knowledge_answer,
        )
    if continued is None:
        return None
    return RoutedReply(
        sentences=continued.sentences,
        classification=Classification(intent=continued.intent, route=continued.route),
        end_conversation=continued.end_conversation,
    )


async def dispatch(
    conversation: Conversation,
    classification: Classification,
    *,
    flow_engine: FlowEngine | None,
    threshold: float = 0.75,
) -> RoutedReply:
    """D-90: dopytanie przed dowolną trasą; sloty nie stanowią zgody na akcję.

    Model decyzyjny zwraca jedną intencję (D-132); `len(intents) > 1` może przyjść tylko
    z innego klasyfikatora i nie jest tu osobnym warunkiem.
    """
    if (
        classification.clarification_needed
        or (
            classification.confidence < threshold
            and classification.route != "knowledge"
            and classification.intent != "connection_check"
        )
        or classification.intent == "unclear"
    ):
        reply = responder.clarify(classification.intents)
        return RoutedReply(sentences=tuple(reply.sentences), classification=classification)
    route = classification.route
    if route == "action":
        return await _start_action(conversation, classification, flow_engine)
    if route == "escalation":
        reply = responder.escalation(classification.intent)
        return RoutedReply(
            sentences=tuple(reply.sentences),
            classification=classification,
            end_conversation=reply.end_conversation,
            escalation_reason=classification.intent,
        )
    if route == "meta":
        reply = responder.meta(classification.intent)
        return RoutedReply(
            sentences=tuple(reply.sentences),
            classification=classification,
            end_conversation=reply.end_conversation,
        )
    # knowledge (i nieznane → knowledge: bezpieczniej niż akcja)
    return RoutedReply(
        sentences=(),
        classification=classification,
        needs_knowledge=True,
    )


async def _start_action(
    conversation: Conversation,
    classification: Classification,
    flow_engine: FlowEngine | None,
) -> RoutedReply:
    if flow_engine is None:
        reply = responder.technical_problem(reason="flow_unavailable")
        return RoutedReply(
            sentences=tuple(reply.sentences),
            classification=classification,
            end_conversation=reply.end_conversation,
            knowledge_answer=reply.knowledge_answer,
        )
    try:
        started = await flow_engine.start_flow(classification.intent, conversation)
    except Exception:
        logger.exception("flow start failed", extra={"stage": "flow"})
        reply = responder.technical_problem(reason="flow_start")
        return RoutedReply(
            sentences=tuple(reply.sentences),
            classification=classification,
            end_conversation=reply.end_conversation,
            knowledge_answer=reply.knowledge_answer,
        )
    return RoutedReply(
        sentences=started.sentences,
        classification=Classification(intent=started.intent, route=started.route),
        end_conversation=started.end_conversation,
    )
