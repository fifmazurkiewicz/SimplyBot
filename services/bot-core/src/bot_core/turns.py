"""Przebieg jednej tury: router (CORE-05) + eskalacja (CORE-09) + budżet latencji."""

import asyncio
import dataclasses
import logging
import re
import uuid
from collections.abc import AsyncGenerator, Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from bot_core import guardrails, products, responder, router
from bot_core.answer import KnowledgeAnswerer
from bot_core.classifier import Classification, IntentClassifier
from bot_core.config import Settings
from bot_core.conversations import Conversation, PendingClarification
from bot_core.escalation.policy import detect_escalation, is_hard_interrupt
from bot_core.escalation.service import escalate, record_bot, record_user
from bot_core.escalation.store import EscalationStore
from bot_core.flows import FlowEngine
from bot_core.knowledge import Hit, KnowledgeClient, SearchResult
from bot_core.latency import TurnLatencyMs, elapsed_ms
from bot_core.monitoring import capture_technical_error
from bot_core.persona.masking import redact_for_search
from bot_core.tracing import NullTracer, Tracer

logger = logging.getLogger(__name__)

KNOWLEDGE_GROUPS = ["simplybot"]  # D-62
TOP_K = 3
# Gdy klasyfikacja się nie powiodła: bez trasy wiedzy i bez akcji.
FALLBACK = Classification(intent="unclassified", route="meta", confidence=0)


@dataclass(frozen=True)
class TurnEvent:
    kind: Literal["sentence", "filler", "final"]
    text: str | None = None
    classification: Classification | None = None
    citations: tuple[Hit, ...] = ()
    end_conversation: bool = False
    escalation_reason: str | None = None
    ragger_response: dict[str, Any] | None = None
    knowledge_answer: dict[str, Any] | None = None
    latency_ms: dict[str, int] | None = None


VoicePromptResolver = Callable[[Conversation], str | None]


@dataclass(frozen=True)
class TurnDeps:
    settings: Settings
    classifier: IntentClassifier
    knowledge: KnowledgeClient
    escalation_store: EscalationStore
    flow_engine: FlowEngine | None = None
    answerer: KnowledgeAnswerer | None = None
    tracer: Tracer = field(default_factory=NullTracer)
    voice_system_prompt: VoicePromptResolver | None = None


async def run_turn(
    conversation: Conversation,
    text: str,
    deps: TurnDeps,
    *,
    client_latency_ms: dict[str, int] | None = None,
) -> AsyncGenerator[TurnEvent]:
    """Zawsze kończy się zdarzeniem `final`, także po nieoczekiwanym błędzie (ADR 0001 §2)."""
    loop = asyncio.get_running_loop()
    turn_started = loop.time()
    latency = TurnLatencyMs()
    latency.merge_client(client_latency_ms)
    user_latency = latency.client or None
    record_user(conversation, text, latency_ms=user_latency)

    # CORE-10: guardrails przed flow i klasyfikatorem; stan flow zostaje bez zmian.
    verdict = guardrails.check(text)
    if verdict is not None:
        logger.info("guardrail triggered", extra={"stage": "guardrail", "guardrail": verdict.kind})
        classification = Classification(intent=verdict.intent, route="meta")
        deps.tracer.begin_turn(conversation, text)
        guard_reply = responder.guardrail(verdict.kind)
        latency.turn_total_ms = elapsed_ms(turn_started, loop=loop)
        payload = latency.as_dict()
        record_bot(
            conversation,
            guard_reply.sentences,
            intent=classification.intent,
            latency_ms=payload or None,
        )
        deps.tracer.end_turn(classification, guard_reply)
        for sentence in guard_reply.sentences:
            yield TurnEvent("sentence", text=sentence)
        logger.info("turn latency", extra=latency.log_extra(conversation.conversation_id))
        yield TurnEvent(
            "final",
            classification=classification,
            end_conversation=False,
            latency_ms=payload or None,
        )
        return

    active_flow = (
        deps.flow_engine is not None
        and deps.flow_engine.store.get(conversation.conversation_id) is not None
    )
    trace_started = False
    if active_flow and deps.flow_engine is not None:
        # Peek klasyfikatora i szybkie wyjścia flow też są częścią tej tury.
        deps.tracer.begin_turn(conversation, text)
        trace_started = True
        # CORE-09: twarde sygnały eskalacji wygrywają z aktywnym flow (bez commit).
        # Awaria peek → fail-open: kontynuuj flow (REV-07 independent).
        peek = FALLBACK
        try:
            classify_started = loop.time()
            peek = await asyncio.wait_for(
                asyncio.to_thread(deps.classifier.classify, text),
                timeout=deps.settings.timeout_classify_s,
            )
            latency.classify_ms = elapsed_ms(classify_started, loop=loop)
        except Exception:
            logger.warning("classify failed during flow peek", extra={"stage": "classify"})
        if is_hard_interrupt(peek):
            signal = detect_escalation(
                peek, misunderstanding_count=conversation.misunderstanding_count
            )
            reason = signal.reason if signal is not None else peek.intent
            latency.turn_total_ms = elapsed_ms(turn_started, loop=loop)
            payload = latency.as_dict()
            routed = await escalate(
                conversation,
                reason,
                classification=peek,
                escalation_store=deps.escalation_store,
                flow_engine=deps.flow_engine,
                latency_ms=payload or None,
            )
            deps.tracer.end_turn(routed.classification, routed)
            logger.info("turn latency", extra=latency.log_extra(conversation.conversation_id))
            async for event in _emit(routed, latency):
                yield event
            return

    if deps.flow_engine is not None:
        continued = await router.continue_active_flow(conversation, text, deps.flow_engine)
        if continued is not None:
            # Tury flow nie ruszają misunderstanding_count (REV-08).
            deps.tracer.end_turn(continued.classification, continued)
            latency.turn_total_ms = elapsed_ms(turn_started, loop=loop)
            logger.info("turn latency", extra=latency.log_extra(conversation.conversation_id))
            payload = latency.as_dict()
            record_bot(
                conversation,
                continued.sentences,
                intent=continued.classification.intent,
                citations=continued.citations,
                latency_ms=payload or None,
            )
            async for event in _emit(continued, latency):
                yield event
            conversation.mark_ended(continued.end_conversation)
            return

    classification = FALLBACK
    work: asyncio.Task[tuple[Classification, responder.Reply | router.RoutedReply]] | None = None
    if not trace_started:
        deps.tracer.begin_turn(conversation, text)
    try:
        started = loop.time()
        work = asyncio.create_task(_resolve(conversation, text, deps, latency))
        done, _ = await asyncio.wait({work}, timeout=deps.settings.filler_after_s)
        if not done:
            yield TurnEvent("filler", text=responder.FILLER)
        remaining = deps.settings.timeout_first_sentence_s - (
            asyncio.get_running_loop().time() - started
        )
        classification, reply = await asyncio.wait_for(work, timeout=max(remaining, 0.001))
    except Exception as exc:
        # Provider exceptions may contain request text or credentials: no traceback/body.
        logger.warning("turn failed", extra={"stage": "turn"})
        capture_technical_error("turn", exc)
        reply = responder.technical_problem()
    finally:
        # Klient się rozłączył albo budżet minął: nie zostawiamy wyszukiwania w tle.
        if work is not None and not work.done():
            work.cancel()

    latency.turn_total_ms = elapsed_ms(turn_started, loop=loop)
    payload = latency.as_dict()
    if getattr(reply, "escalation_reason", None) is None:
        record_bot(
            conversation,
            reply.sentences,
            intent=classification.intent,
            citations=tuple(getattr(reply, "citations", ()) or ()),
            ragger_response=getattr(reply, "ragger_response", None),
            knowledge_answer=getattr(reply, "knowledge_answer", None),
            latency_ms=payload or None,
        )
    else:
        # Eskalacja z _resolve: record_bot w escalate bez latencji — uzupełnij ostatnią turę bota.
        if conversation.turns and conversation.turns[-1].role == "bot":
            conversation.turns[-1].latency_ms = payload or None
    logger.info("turn latency", extra=latency.log_extra(conversation.conversation_id))
    deps.tracer.end_turn(classification, reply)
    for sentence in reply.sentences:
        yield TurnEvent("sentence", text=sentence)
    # REV-01: nigdy nie obniżaj ended (równoległa eskalacja mogła już zakończyć).
    conversation.mark_ended(reply.end_conversation)
    yield TurnEvent(
        "final",
        classification=classification,
        escalation_reason=getattr(reply, "escalation_reason", None),
        citations=tuple(reply.citations),
        end_conversation=conversation.ended,
        ragger_response=getattr(reply, "ragger_response", None),
        knowledge_answer=getattr(reply, "knowledge_answer", None),
        latency_ms=payload or None,
    )


async def _resolve(
    conversation: Conversation,
    text: str,
    deps: TurnDeps,
    latency: TurnLatencyMs,
) -> tuple[Classification, responder.Reply | router.RoutedReply]:
    loop = asyncio.get_running_loop()
    if _is_acknowledgement(text):
        # „aha”, „ok”: potwierdzenie bez prośby; pending zostaje, jeśli bot czeka na odpowiedź.
        conversation.misunderstanding_count = 0
        pending_ack = conversation.pending_clarification
        return Classification(intent="acknowledgement", route="meta"), responder.acknowledge(
            pending_bot_text=pending_ack.bot_text if pending_ack else None
        )
    classify_started = loop.time()
    classification = await asyncio.wait_for(
        asyncio.to_thread(deps.classifier.classify, text), timeout=deps.settings.timeout_classify_s
    )
    latency.classify_ms = elapsed_ms(classify_started, loop=loop)
    signal = detect_escalation(
        classification, misunderstanding_count=conversation.misunderstanding_count
    )
    if signal is not None:
        routed = await escalate(
            conversation,
            signal.reason,
            classification=classification,
            escalation_store=deps.escalation_store,
            flow_engine=deps.flow_engine,
        )
        return routed.classification, routed
    # Dopytanie bota czeka na slot: krótka odpowiedź uzupełnia oczekujące pytanie (D-104).
    pending = conversation.pending_clarification
    conversation.pending_clarification = None
    question_text = text
    if pending is not None and _is_short_answer(text):
        question_text = f"{pending.question} {text}"[:_MAX_PENDING_CHARS]
        classify_started = loop.time()
        classification = await asyncio.wait_for(
            asyncio.to_thread(deps.classifier.classify, question_text),
            timeout=deps.settings.timeout_classify_s,
        )
        latency.classify_ms = (latency.classify_ms or 0) + elapsed_ms(classify_started, loop=loop)
        if (
            classification.intent == "unclear"
            and pending.classification is not None
            and _answers_clarification(text, pending)
        ):
            # Model nie rozpoznał samej odpowiedzi, ale ta dotyczy opcji z dopytania:
            # zostajemy przy intencji pierwotnego pytania.
            classification = dataclasses.replace(
                pending.classification, search_query=question_text, clarification_needed=False
            )
    mention = products.detect(text)
    if mention is not None:
        conversation.product_id = mention.product.product_id
        if mention.pure_declaration:
            conversation.misunderstanding_count = 0
            declared = Classification(intent="product_declared", route="meta")
            return declared, responder.Reply(sentences=products.acknowledge(mention.product))
    if classification.intent == "unclear" and len(classification.intents) <= 1:
        conversation.misunderstanding_count += 1
        return classification, responder.clarify_unclear(channel=conversation.channel)
    conversation.misunderstanding_count = 0
    routed = await router.dispatch(
        conversation,
        classification,
        flow_engine=deps.flow_engine,
        threshold=deps.settings.classifier_threshold,
    )
    if not routed.needs_knowledge:
        return classification, routed
    if (
        classification.intent == "fees_question"
        and not conversation.product_id
        and deps.answerer is None
    ):
        # Bez LLM nie ma kto ocenić, czy dokumenty różnią się per produkt: pierwszy
        # fragment byłby zgadniętą taryfą. Z LLM decyzję o dopytaniu podejmuje prompt (F4).
        reply = responder.clarify_product()
        _remember_clarification(conversation, question_text, reply, classification)
        return dataclasses.replace(classification, clarification_needed=True), reply
    local_clarify = _fee_clarification(conversation, classification)
    if local_clarify is not None:
        _remember_clarification(conversation, question_text, local_clarify, classification)
        return dataclasses.replace(classification, clarification_needed=True), local_clarify
    query = _safe_search_query(classification)
    if query is None:
        return classification, responder.clarify_search()
    product = products.PRODUCTS.get(conversation.product_id or "")
    if classification.intent == "fees_question":
        query = products.augment_query(query, product)
    prompt_override = (
        deps.voice_system_prompt(conversation) if deps.voice_system_prompt is not None else None
    )
    # G2: model ocenia trafność fragmentów względem pytania klienta, nie względem
    # zapytania wyszukiwania („Opłata za kartę” pasowało do każdej opłaty kartowej).
    question = (
        question_text
        if product is None
        else (f"{question_text} (produkt z rozmowy: {product.name})")
    )
    if pending is not None and question_text != text:
        question += f" [dopytanie bota: {pending.bot_text}; odpowiedź klienta: {text}]"
    reply = await _answer_from_knowledge(
        query,
        deps,
        conversation.channel,
        latency,
        system_prompt=prompt_override,
        product=product,
        question=question,
    )
    if (reply.knowledge_answer or {}).get("needs_clarification"):
        classification = dataclasses.replace(classification, clarification_needed=True)
        _remember_clarification(conversation, question_text, reply, classification)
    return classification, reply


_MAX_PENDING_CHARS = 500
_SHORT_ANSWER_WORDS = 6


_ACK_WORDS = frozenset(
    [
        "aha",
        "ach",
        "ok",
        "okej",
        "okay",
        "oki",
        "rozumiem",
        "jasne",
        "dobrze",
        "super",
        "świetnie",
        "mhm",
        "no",
        "tak",
        "w",
        "porządku",
        "spoko",
        "git",
    ]
)


def _is_acknowledgement(text: str) -> bool:
    words = re.findall(r"\w+", text.lower())
    return 0 < len(words) <= 3 and all(w in _ACK_WORDS for w in words) and words != ["tak"]


def _is_short_answer(text: str) -> bool:
    """Krótka wypowiedź bez pytajnika to odpowiedź na dopytanie, nie nowe pytanie."""
    return "?" not in text and 0 < len(text.split()) <= _SHORT_ANSWER_WORDS


def _prefixes(text: str) -> set[str]:
    return {w[:4] for w in re.findall(r"\w+", text.lower()) if len(w) >= 4}


def _answers_clarification(text: str, pending: PendingClarification) -> bool:
    """Odpowiedź wskazuje opcję z dopytania (wspólny rdzeń słowa) albo produkt z katalogu."""
    return products.detect(text) is not None or bool(_prefixes(text) & _prefixes(pending.bot_text))


def _remember_clarification(
    conversation: Conversation,
    question: str,
    reply: responder.Reply,
    classification: Classification,
) -> None:
    conversation.pending_clarification = PendingClarification(
        question=question,
        bot_text=" ".join(reply.sentences)[:_MAX_PENDING_CHARS],
        classification=classification,
    )


async def _emit(routed: router.RoutedReply, latency: TurnLatencyMs) -> AsyncGenerator[TurnEvent]:
    payload = latency.as_dict()
    for sentence in routed.sentences:
        yield TurnEvent("sentence", text=sentence)
    yield TurnEvent(
        "final",
        classification=routed.classification,
        citations=routed.citations,
        end_conversation=routed.end_conversation,
        escalation_reason=routed.escalation_reason,
        latency_ms=payload or None,
    )


# Stawka zależy wprost od produktu (prowadzenie konta, wymiana karty) albo nie wiadomo,
# o jaką opłatę chodzi — G1 id 6, 9, 10: dowolny fragment z kwotą wyglądał na odpowiedź.
_PRODUCT_DEPENDENT_FEE_TOPICS = frozenset({"account", "card_replacement"})


def _fee_clarification(
    conversation: Conversation, classification: Classification
) -> responder.Reply | None:
    if classification.intent != "fees_question":
        return None
    slots = classification.slots
    if conversation.product_id or slots.get("product_id") or slots.get("fee_detail"):
        return None
    topic = slots.get("fee_topic")
    if topic is None:
        return responder.clarify_fee()
    if topic in _PRODUCT_DEPENDENT_FEE_TOPICS:
        return responder.clarify_product()
    return None


_REDACTION_MARKERS = re.compile(r"\[[a-z_]+\]")


def _safe_search_query(classification: Classification) -> str | None:
    raw = classification.search_query
    if not raw or not raw.strip():
        return None
    query = redact_for_search(raw.strip())
    # Po redakcji zostały same znaczniki ([pesel], [email]) albo maski (****): brak treści
    # pytania, więc nie szukamy w Raggerze (przypadkowe trafienia), tylko dopytujemy.
    if not any(ch.isalpha() for ch in _REDACTION_MARKERS.sub("", query)):
        return None
    return query


async def _answer_from_knowledge(
    query: str,
    deps: TurnDeps,
    channel: Literal["text", "voice"],
    latency: TurnLatencyMs,
    *,
    system_prompt: str | None = None,
    product: products.Product | None = None,
    question: str | None = None,
) -> responder.Reply:
    loop = asyncio.get_running_loop()
    ragger_started = loop.time()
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
    except Exception as exc:
        # Awaria klienta wiedzy nie może przerwać rozmowy; treść wypowiedzi nie trafia do logu.
        logger.warning("knowledge search failed", extra={"stage": "ragger_search"})
        capture_technical_error("ragger_search", exc)
        result = SearchResult(status="unavailable")
    latency.ragger_ms = elapsed_ms(ragger_started, loop=loop)
    over_ms = latency.ragger_ms - int(deps.settings.budget_knowledge_s * 1000)
    if over_ms > 0 and result.status != "unavailable":
        # Miękki budżet (D-103): odpowiedź i tak powstaje; informacja tylko diagnostyczna.
        latency.ragger_over_budget_ms = over_ms
        logger.warning("knowledge budget exceeded", extra={"stage": "ragger_search"})
    result = products.prefer_product_hits(result, product)
    if deps.answerer is not None:
        llm_started = loop.time()
        reply = await asyncio.to_thread(
            deps.answerer.answer,
            result,
            question or query,
            channel=channel,
            system_prompt=system_prompt,
        )
        latency.llm_ms = elapsed_ms(llm_started, loop=loop)
    else:
        reply = responder.from_knowledge(result)
    # Operator widzi surową odpowiedź Raggera także przy no_evidence (final + zapis tury).
    return dataclasses.replace(reply, ragger_response=result.raw_response)
