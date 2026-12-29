"""Przebieg jednej tury: router (CORE-05) + eskalacja (CORE-09) + budżet latencji."""

import asyncio
import dataclasses
import json
import logging
import re
import time
import uuid
from collections.abc import AsyncGenerator, Callable
from contextvars import ContextVar
from dataclasses import dataclass, field
from difflib import get_close_matches
from typing import Any, Literal

import logbuffer

from bot_core import guardrails, products, recall, responder, router
from bot_core.answer import KnowledgeAnswerer, plain_markdown, speak_sentence, speakable
from bot_core.classifier import Classification, IntentClassifier, classifier_history
from bot_core.config import Settings, knowledge_limit_s, turn_limit_s
from bot_core.conversations import Conversation, PendingClarification, StoredTurn
from bot_core.debug_trace import (
    TurnDebugCollector,
    dialog_state_snapshot,
    get_collector,
    outcome_reason,
    reset_collector,
    set_collector,
)
from bot_core.escalation.policy import detect_escalation, is_hard_interrupt
from bot_core.escalation.service import escalate, join_reply, record_bot, record_user
from bot_core.escalation.store import EscalationStore
from bot_core.flows import FlowEngine
from bot_core.flows.definitions import FLOWS_BY_INTENT
from bot_core.intent_classifier import PROMPT as CLASSIFIER_PROMPT
from bot_core.intent_classifier import local_slots, safe_query
from bot_core.knowledge import SEARCH_PATH, Hit, KnowledgeClient, SearchResult
from bot_core.latency import TurnLatencyMs, elapsed_ms
from bot_core.openrouter import MODEL
from bot_core.persona.masking import redact_for_search
from bot_core.prompts import with_answer_rules
from bot_core.query_rewrite import REASONING_EFFORT as REWRITE_REASONING_EFFORT
from bot_core.query_rewrite import QueryRewriter
from bot_core.spans import observation, ttft_metrics, turn_started_at
from bot_core.tracing import NullTracer, Tracer

logger = logging.getLogger(__name__)

KNOWLEDGE_GROUPS = ["simplybot"]  # D-62
# Pytania o opłaty: taryfa to wiele podobnych tabel; wiersz właściwej czynności/produktu bywa
# poza pierwszą trójką. Pobieramy szerzej i porządkujemy lokalnie (do modelu: answer_max_docs).
FEES_SEARCH_K = 10
# Gdy klasyfikacja się nie powiodła: bez trasy wiedzy i bez akcji.
FALLBACK = Classification(intent="unclassified", route="meta", confidence=0)


def _search_groups(conversation: Conversation, deps: "TurnDeps") -> list[str]:
    """Grupa tej rozmowy; utrata dostępu właściciela w trakcie rozmowy wraca do grupy bazowej."""
    group = conversation.doc_group
    if (
        group not in KNOWLEDGE_GROUPS
        and deps.group_access is not None
        and not deps.group_access(conversation.owner_account_id, group)
    ):
        return list(KNOWLEDGE_GROUPS)
    return [group]


@dataclass(frozen=True)
class TurnEvent:
    kind: Literal["sentence", "delta", "retract", "filler", "final"]
    text: str | None = None
    classification: Classification | None = None
    citations: tuple[Hit, ...] = ()
    end_conversation: bool = False
    escalation_reason: str | None = None
    ragger_response: dict[str, Any] | None = None
    knowledge_answer: dict[str, Any] | None = None
    latency_ms: dict[str, int] | None = None


@dataclass
class SentenceSink:
    """Zdania i przyrosty (D-165) wypuszczone w trakcie generowania (wątek → pętla zdarzeń)."""

    loop: asyncio.AbstractEventLoop
    queue: "asyncio.Queue[TurnEvent]" = field(default_factory=asyncio.Queue)

    def put(self, sentence: str) -> None:
        self._put(TurnEvent("sentence", text=sentence))

    def draft(self, piece: str | None) -> None:
        """Przyrost zdania w budowie; `None` = wycofanie pokazanych przyrostów."""
        event = TurnEvent("retract") if piece is None else TurnEvent("delta", text=piece)
        self._put(event)

    def _put(self, event: TurnEvent) -> None:
        self.loop.call_soon_threadsafe(self.queue.put_nowait, event)


_sentence_sink: ContextVar[SentenceSink | None] = ContextVar("bot_core_sentence_sink", default=None)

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
    query_rewriter: QueryRewriter | None = None
    # D-125: (owner_account_id, group_id) → czy konto nadal może przeszukiwać grupę.
    group_access: Callable[[str, str], bool] | None = None


def _turn_failure_reason(exc: BaseException) -> str:
    """Krótki kod bez treści wyjątku (PII / sekrety mogą być w message)."""
    if isinstance(exc, TimeoutError):
        return "timeout"
    name = type(exc).__name__
    code = "".join(ch for ch in name if ch.isalnum() or ch == "_")
    return (code[:64] if code else "error") or "error"


def _finish_debug(
    collector: TurnDebugCollector | None,
    *,
    classification: Classification | None,
    reply: Any,
    latency: TurnLatencyMs,
    guardrail: str | None = None,
    turn_limit_ms: int | None = None,
) -> dict[str, Any] | None:
    if collector is None:
        return None
    collector.set_timing(
        stages={
            "classify_ms": latency.classify_ms,
            "rewrite_ms": latency.rewrite_ms,
            "ragger_ms": latency.ragger_ms,
            "answer_llm_ms": latency.llm_ms,
            **ttft_metrics(),
            # tts_ms liczy gateway głosu po zakończeniu tury (poza śladem bot-core).
            **{k: v for k, v in latency.client.items() if k in ("stt_ms", "tts_ms")},
        },
        turn_limit_ms=turn_limit_ms,
        timeout_stage=(
            str(ka["failure_reason"]).partition(":")[2] or None
            if isinstance(ka := getattr(reply, "knowledge_answer", None), dict)
            and str(ka.get("failure_reason", "")).startswith("timeout:")
            else None
        ),
    )
    citations = tuple(getattr(reply, "citations", ()) or ())
    knowledge_answer = getattr(reply, "knowledge_answer", None)
    escalation_reason = getattr(reply, "escalation_reason", None)
    failure_reason = None
    if isinstance(knowledge_answer, dict):
        raw = knowledge_answer.get("failure_reason")
        if isinstance(raw, str) and raw.strip():
            failure_reason = raw.strip()[:64]
    clarification = bool(
        getattr(classification, "clarification_needed", False)
        or (knowledge_answer or {}).get("needs_clarification")
    )
    collector.turn_total_ms = latency.turn_total_ms
    collector.request_id = logbuffer.current().get("request_id")
    collector.set_outcome(
        reason=outcome_reason(
            classification=classification,
            clarification_needed=clarification,
            citations=bool(citations),
            knowledge_answer=knowledge_answer if isinstance(knowledge_answer, dict) else None,
            escalation_reason=escalation_reason,
            guardrail=guardrail,
            failure_reason=failure_reason,
        ),
        final_text=join_reply(list(getattr(reply, "sentences", ()) or ())),
        intent=classification.intent if classification is not None else None,
        clarify_reason=(
            str(knowledge_answer["reason"])[:64]
            if isinstance(knowledge_answer, dict) and knowledge_answer.get("reason")
            else None
        ),
    )
    collector.finalize_answer(
        reason=collector.outcome["reason"] if collector.outcome else "response",
        failure_reason=failure_reason,
        clarify_reason=collector.outcome["clarify_reason"] if collector.outcome else None,
    )
    return collector.as_dict()


def _note_classifier(
    collector: TurnDebugCollector | None,
    text: str,
    deps: TurnDeps,
    classification: Classification,
) -> None:
    if collector is None:
        return
    if not any(p.get("kind") == "classifier" for p in collector.prompts):
        collector.add_prompt(
            kind="classifier",
            text=CLASSIFIER_PROMPT,
            prompt_id="classifier:catalog",
            profile_id=collector.dialog_state.get("profile_id"),
        )
    collector.set_classifier(
        message=text,
        classification=classification,
    )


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
    turn_started_at.set(time.perf_counter())
    latency = TurnLatencyMs()
    latency.merge_client(client_latency_ms)
    user_latency = latency.client or None
    record_user(conversation, text, latency_ms=user_latency)
    # D-147: propozycja bota ważna tylko w tej turze (następnej po odpowiedzi, która ją złożyła).
    offer, conversation.pending_offer = conversation.pending_offer, None
    # turn_id = indeks tury w zakładce Debug (liczba wcześniejszych odpowiedzi bota).
    logbuffer.bind(
        conversation_id=conversation.conversation_id,
        turn_id=str(sum(turn.role == "bot" for turn in conversation.turns)),
        user_id=conversation.owner_account_id,
    )
    logger.info("turn started", extra={"stage": "turn"})

    collector = TurnDebugCollector(
        user_text=text,
        dialog_state=dialog_state_snapshot(conversation),
    )
    debug_token = set_collector(collector)

    try:
        # CORE-10: guardrails przed flow i klasyfikatorem; stan flow zostaje bez zmian.
        verdict = guardrails.check(text)
        if verdict is not None:
            logger.info(
                "guardrail triggered", extra={"stage": "guardrail", "guardrail": verdict.kind}
            )
            classification = Classification(intent=verdict.intent, route="meta")
            deps.tracer.begin_turn(conversation, text)
            guard_reply = responder.guardrail(verdict.kind)
            latency.turn_total_ms = elapsed_ms(turn_started, loop=loop)
            payload = latency.as_dict()
            debug = _finish_debug(
                collector,
                classification=classification,
                reply=guard_reply,
                latency=latency,
                guardrail=verdict.kind,
            )
            record_bot(
                conversation,
                guard_reply.sentences,
                intent=classification.intent,
                latency_ms=payload or None,
                debug_trace=debug,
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
                _note_classifier(collector, text, deps, peek)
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
                debug = _finish_debug(
                    collector, classification=routed.classification, reply=routed, latency=latency
                )
                if conversation.turns and conversation.turns[-1].role == "bot":
                    conversation.turns[-1].debug_trace = debug
                deps.tracer.end_turn(routed.classification, routed)
                logger.info("turn latency", extra=latency.log_extra(conversation.conversation_id))
                async for event in _emit(routed, latency):
                    yield event
                return

            if peek.intent in recall.INTENTS and not peek.clarification_needed:
                # D-140: prośba o powtórzenie nie jest odpowiedzią na krok flow; stan zostaje.
                recalled = (
                    recall.sources(conversation)
                    if peek.intent == "source_request"
                    else recall.repeat(conversation)
                )
                latency.turn_total_ms = elapsed_ms(turn_started, loop=loop)
                payload = latency.as_dict()
                debug = _finish_debug(
                    collector, classification=peek, reply=recalled, latency=latency
                )
                record_bot(
                    conversation,
                    recalled.sentences,
                    intent=peek.intent,
                    citations=recalled.citations,
                    latency_ms=payload or None,
                    debug_trace=debug,
                )
                deps.tracer.end_turn(peek, recalled)
                logger.info("turn latency", extra=latency.log_extra(conversation.conversation_id))
                for sentence in recalled.sentences:
                    yield TurnEvent("sentence", text=sentence)
                yield TurnEvent(
                    "final",
                    classification=peek,
                    citations=tuple(recalled.citations),
                    latency_ms=payload or None,
                )
                return

        if deps.flow_engine is not None:
            continued = await router.continue_active_flow(conversation, text, deps.flow_engine)
            if continued is not None:
                # Tury flow nie ruszają misunderstanding_count (REV-08).
                deps.tracer.end_turn(continued.classification, continued)
                latency.turn_total_ms = elapsed_ms(turn_started, loop=loop)
                logger.info("turn latency", extra=latency.log_extra(conversation.conversation_id))
                payload = latency.as_dict()
                debug = _finish_debug(
                    collector,
                    classification=continued.classification,
                    reply=continued,
                    latency=latency,
                )
                record_bot(
                    conversation,
                    continued.sentences,
                    intent=continued.classification.intent,
                    citations=continued.citations,
                    knowledge_answer=continued.knowledge_answer,
                    latency_ms=payload or None,
                    debug_trace=debug,
                )
                async for event in _emit(continued, latency):
                    yield event
                conversation.mark_ended(continued.end_conversation)
                return

        classification = FALLBACK
        spoken: list[str] = []
        work: asyncio.Task[tuple[Classification, responder.Reply | router.RoutedReply]] | None = (
            None
        )
        if not trace_started:
            deps.tracer.begin_turn(conversation, text)
        sink_token = None
        drafting = False  # klient ma przyrosty bez gotowego zdania (D-165)
        try:
            started = loop.time()
            knowledge_started = asyncio.Event()
            sink = SentenceSink(loop)
            sink_token = _sentence_sink.set(sink)
            work = asyncio.create_task(
                _resolve(conversation, text, deps, latency, knowledge_started, offer)
            )
            # Wypełniacz tylko, gdy idziemy po wiedzę (Ragger); meta / out_of_scope / dopytanie
            # odpowiadają od razu i „Chwileczkę, sprawdzam” byłoby fałszywą obietnicą.
            # Gdy sama klasyfikacja mocno się przeciąga (nie wiemy jeszcze, dokąd idziemy),
            # po `_OVERDUE_FACTOR × filler_after_s` mówimy wypełniacz, żeby nie było ciszy.
            gate = asyncio.create_task(knowledge_started.wait())
            await asyncio.wait(
                {work, gate},
                timeout=deps.settings.filler_after_s * _OVERDUE_FACTOR,
                return_when=asyncio.FIRST_COMPLETED,
            )
            gate.cancel()
            if not work.done():
                done, _ = await asyncio.wait({work}, timeout=deps.settings.filler_after_s)
                if not done:
                    filler = (
                        responder.voice_filler(conversation.last_voice_filler)
                        if conversation.channel == "voice"
                        else responder.FILLER
                    )
                    if conversation.channel == "voice":
                        conversation.last_voice_filler = filler
                    yield TurnEvent("filler", text=filler)
            remaining = turn_limit_s(deps.settings, conversation.channel) - (
                asyncio.get_running_loop().time() - started
            )
            deadline = loop.time() + max(remaining, 0.001)
            while True:
                # Zdania odpowiedzi LLM wychodzą do klienta od razu, przed końcem pracy.
                getter: asyncio.Future[TurnEvent] = asyncio.ensure_future(sink.queue.get())
                waiting: Any = {work, getter}
                ready: Any
                ready, _ = await asyncio.wait(
                    waiting,
                    timeout=max(deadline - loop.time(), 0.001),
                    return_when=asyncio.FIRST_COMPLETED,
                )
                if getter in ready:
                    event = getter.result()
                    drafting = event.kind == "delta"
                    if event.kind == "sentence":
                        spoken.append(event.text or "")
                    yield event
                    continue
                getter.cancel()
                if work not in ready:
                    raise TimeoutError
                break
            while not sink.queue.empty():
                event = sink.queue.get_nowait()
                drafting = event.kind == "delta"
                if event.kind == "sentence":
                    spoken.append(event.text or "")
                yield event
            classification, reply = work.result()
        except Exception as exc:
            # Treść wyjątku może mieć PII/sekrety — do logu tylko kod + stack po redakcji.
            reason = _turn_failure_reason(exc)
            logger.warning(
                "turn failed reason=%s",
                reason,
                extra={"stage": "turn", "failure_reason": reason},
                exc_info=True,
            )
            stage = latency.close_stage(loop=loop)
            if latency.classification is not None:
                # Timeout/awaria po klasyfikacji nie gubi intencji (Debug, zapis tury).
                classification = latency.classification
            if isinstance(exc, TimeoutError):
                reply = responder.not_found_in_time(stage)
                logger.warning("turn timeout stage=%s", stage, extra={"stage": stage or "turn"})
            else:
                reply = responder.technical_problem(reason=reason)
        finally:
            # Klient się rozłączył albo budżet minął: nie zostawiamy wyszukiwania w tle.
            if work is not None and not work.done():
                work.cancel()
            if sink_token is not None:
                _sentence_sink.reset(sink_token)

        if drafting:  # błąd, limit czasu albo odrzucona odpowiedź w połowie zdania
            yield TurnEvent("retract")
        if spoken and list(reply.sentences[: len(spoken)]) != spoken:
            # Klient już usłyszał te zdania (odpowiedź przerwana lub odrzucona w trakcie):
            # zostają w zapisie tury, a nowa treść idzie po nich.
            reply = dataclasses.replace(reply, sentences=[*spoken, *reply.sentences])  # type: ignore[arg-type,unused-ignore]
        if conversation.channel == "voice":
            # D-161: zabezpieczenie — formatowanie nie dotrze do TTS ani do zapisu tury,
            # skądkolwiek przyszło (model, szablon, powtórzenie historii).
            plain = [plain_markdown(sentence) for sentence in reply.sentences]
            reply = dataclasses.replace(reply, sentences=plain)  # type: ignore[arg-type,unused-ignore]
        latency.turn_total_ms = elapsed_ms(turn_started, loop=loop)
        payload = latency.as_dict()
        debug = _finish_debug(
            collector,
            classification=classification,
            reply=reply,
            latency=latency,
            turn_limit_ms=int(turn_limit_s(deps.settings, conversation.channel) * 1000),
        )
        conversation.pending_offer = _offer_from_reply(reply, conversation)
        if getattr(reply, "escalation_reason", None) is None:
            record_bot(
                conversation,
                reply.sentences,
                intent=classification.intent,
                citations=tuple(getattr(reply, "citations", ()) or ()),
                ragger_response=getattr(reply, "ragger_response", None),
                knowledge_answer=getattr(reply, "knowledge_answer", None),
                latency_ms=payload or None,
                debug_trace=debug,
            )
        else:
            # Eskalacja z _resolve: record_bot w escalate bez latencji — dopisz ślad.
            if conversation.turns and conversation.turns[-1].role == "bot":
                conversation.turns[-1].latency_ms = payload or None
                conversation.turns[-1].debug_trace = debug
        logger.info(
            "turn latency",
            extra=latency.log_extra(conversation.conversation_id, **ttft_metrics()),
        )
        logger.info(
            "turn finished",
            extra={"stage": "turn", "intent": classification.intent, "kind": classification.route},
        )
        deps.tracer.end_turn(classification, reply)
        for sentence in list(reply.sentences)[len(spoken) :]:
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
    finally:
        deps.tracer.abort_turn()
        reset_collector(debug_token)


def _classifier_context(conversation: Conversation, count: int) -> str:
    exchanges: list[str] = []
    remaining = 4000
    bot_text = None
    for i in range(len(conversation.turns) - 2, -1, -1):
        if len(exchanges) == count:
            break
        turn = conversation.turns[i]
        if turn.intent == "live_speech":
            continue
        if turn.role == "bot":
            bot_text = turn.text
        elif bot_text is not None:
            exchange = json.dumps(
                {
                    "klient": redact_for_search(turn.text)[:320],
                    "bot": redact_for_search(bot_text)[:320],
                },
                ensure_ascii=False,
            )
            if len(exchange) > remaining:
                break
            exchanges.append(exchange)
            remaining -= len(exchange) + 1
            bot_text = None
    return "\n".join(reversed(exchanges))


async def _resolve(
    conversation: Conversation,
    text: str,
    deps: TurnDeps,
    latency: TurnLatencyMs,
    knowledge_started: asyncio.Event | None = None,
    offer: str | None = None,
) -> tuple[Classification, responder.Reply | router.RoutedReply]:
    loop = asyncio.get_running_loop()
    if conversation.pending_clarification is None and (closing := _closing_intent(text)):
        # D-167: samo podziękowanie / pożegnanie zamyka rozmowę zawsze (nie tylko po propozycji),
        # bez klasyfikatora (bywał unclear 0.50) i bez Raggera.
        conversation.misunderstanding_count = 0
        reply = responder.meta(closing)
        if conversation.channel == "voice" and not reply.end_conversation:
            # Głos (Gemini Live): „Jasne. Super, dziękuję.” na końcu to pożegnanie → end_call.
            reply = dataclasses.replace(reply, end_conversation=True)  # type: ignore[arg-type,unused-ignore]
        return Classification(intent=closing, route="meta"), reply
    if offer and (topic := _affirm_with_topic(text)):
        # D-167: „tak natychmiastowe przelewy” po propozycji = pytanie o ten temat (z produktem).
        text, offer = _with_client_product(conversation, topic), None
    if offer and (rest := _decline_with_question(text)):
        # D-166: „Nie. <nowe pytanie>” odrzuca propozycję i zadaje nowe pytanie.
        text, offer = _with_client_product(conversation, rest), None
    if offer and _is_refusal(text) and not _THANKS.search(text):
        # D-147: „nie” po propozycji bota to odmowa tej propozycji, nie koniec rozmowy.
        # „Nie, dziękuję” to pożegnanie (klasyfikator), nie odmowa jednej propozycji.
        conversation.misunderstanding_count = 0
        return Classification(intent="acknowledgement", route="meta"), responder.Reply(
            sentences=["Dobrze. W czym jeszcze mogę pomóc?"]
        )
    short_no_after_answer = (
        conversation.pending_clarification is None
        and text.lower().strip(" .!?") == "nie"
        and any(turn.role == "bot" for turn in conversation.turns)
    )
    # Przy propozycji „jasne”, „dobrze” to zgoda: decyduje model, tylko „aha” zostaje wtrąceniem.
    passive_ack = offer is None or set(re.findall(r"\w+", text.lower())) <= _PASSIVE_ACKS
    if (_is_acknowledgement(text) and passive_ack) or short_no_after_answer:
        # „aha”, „ok”: potwierdzenie bez prośby; pending zostaje, jeśli bot czeka na odpowiedź.
        conversation.misunderstanding_count = 0
        pending_ack = conversation.pending_clarification
        return Classification(intent="acknowledgement", route="meta"), responder.acknowledge(
            pending_bot_text=pending_ack.bot_text if pending_ack else None
        )
    history = _classifier_context(conversation, deps.settings.classifier_history_turns)
    if offer:
        # Propozycja stoi na końcu odpowiedzi, którą kontekst przycina; model ma ją widzieć.
        history += "\n" + json.dumps({"propozycja_bota": offer}, ensure_ascii=False)
    classifier_history.set(history)  # _resolve runs in a dedicated per-turn task.
    correction = conversation.voice_fee_correction
    conversation.voice_fee_correction = None
    if correction and text.lower().strip(" .!?") in {"tak", "tak chodziło o przelew"}:
        text = correction
    prefetch = None if offer else _start_rewrite_prefetch(conversation, text, deps)
    if offer and _is_affirmation(text):
        # D-166: „Tak” / „Tak, mam Konto X” po propozycji to zgoda — przed klasyfikacją, która
        # krótkie zdanie z nazwą produktu uznaje za unclear.
        classification = Classification(intent="accept_offer", route="meta", confidence=1)
    else:
        classify_started = loop.time()
        latency.enter("classify", loop=loop)
        classification = await asyncio.wait_for(
            asyncio.to_thread(deps.classifier.classify, text),
            timeout=deps.settings.timeout_classify_s,
        )
        latency.classify_ms = elapsed_ms(classify_started, loop=loop)
        latency.leave()
        latency.classification = classification
        _note_classifier(get_collector(), text, deps, classification)
        debug = get_collector()
        if debug and debug.classifier_input is not None:
            debug.classifier_input["history"] = history
    if classification.intent == "accept_offer":
        if offer:
            # D-147: pytaniem klienta staje się propozycja bota; dalej zwykła ścieżka wiedzy.
            text = _accepted_question(conversation, offer, text)
            prefetch = _start_rewrite_prefetch(conversation, text, deps)
            classification = Classification(
                intent="banking_general",
                route="knowledge",
                intents=("banking_general",),
                confidence=classification.confidence,
                cost_usd=classification.cost_usd,
                slots=local_slots("banking_general", text),
            )
        else:
            classification = dataclasses.replace(
                classification, intent="unclear", route="meta", clarification_needed=True
            )
    if (
        conversation.channel == "voice"
        and classification.intent in {"unclear", "out_of_scope", "banking_general"}
        and classification.confidence < deps.settings.classifier_threshold
        and (
            term := re.fullmatch(
                r"(?:ile kosztuje|jaka jest opłata za) (\w+)[?.! ]*", text.strip(), re.I
            )
        )
        and term[1].casefold() != "przelew"
        and (
            term[1].casefold() == "przegląd"
            or get_close_matches(term[1].casefold(), ["przelew"], cutoff=0.76)
        )
    ):
        conversation.voice_fee_correction = "Ile kosztuje przelew?"
        return dataclasses.replace(classification, clarification_needed=True), responder.Reply(
            sentences=[_CORRECTION_QUESTION]
        )
    if (
        len(classification.intents) <= 1
        and (
            classification.intent == "unclear"
            or (
                conversation.pending_clarification is not None
                and classification.intent in {"out_of_scope", "fees_question"}
            )
        )
        and products.is_catalog_question(text)
    ):
        classification = Classification(intent="product_catalog", route="meta")
    if (
        classification.failure is None
        and len(classification.intents) <= 1
        and classification.intent in {"unclear", "banking_general", "reformat_request"}
        and products.is_catalog_listing(text)
    ):
        # Prośba o katalog w formie („wszystkie konta w tabelce”): lista z katalogu, nie Ragger.
        classification = Classification(intent="product_catalog", route="meta")
    if (
        classification.failure is None
        and len(classification.intents) <= 1
        and classification.intent == "unclear"
        and (new_intent := _format_question_intent(text)) is not None
    ):
        # Format + nowe pytanie („przygotuj tabelkę dla opłaty za przelew blik”) to pytanie
        # merytoryczne z życzeniem formy, nie „unclear”; formę dostaje generator odpowiedzi.
        classification = _as_knowledge(classification, new_intent, text)
    if (
        conversation.channel == "voice"
        and classification.failure is None
        and len(classification.intents) <= 1
        and classification.intent == "unclear"
        and _is_voice_form_request(text)
        and recall.content_answer_for(conversation, text) is not None
    ):
        # D-161: „pokaż”/„w tabelce” w głosie (także zniekształcone przez ASR) to prośba
        # o odczytanie ostatniej odpowiedzi, nie „nie zrozumiałem”.
        classification = Classification(intent="reformat_request", route="meta")
    if classification.failure is not None:
        # Awaria/timeout modelu to brak oceny, nie „nie zrozumiałem”: pytamy Raggera, a LLM
        # odpowiadający oceni, czy dokumenty pasują. Akcje stąd nie startują (route knowledge).
        classification = dataclasses.replace(
            classification,
            intent="banking_general",
            intents=("banking_general",),
            route="knowledge",
            clarification_needed=False,
            search_query=None,
        )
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
    if classification.intent == "reformat_request" and not classification.clarification_needed:
        # D-154: ta sama odpowiedź w innej formie, bez Raggera; głos nie ma tabel (powtórka).
        conversation.misunderstanding_count = 0
        reformatted = await _reformat(conversation, text, deps)
        if reformatted is not None:
            return classification, reformatted
        # Brak wcześniejszej odpowiedzi z treścią: to nowe pytanie, nie przeformatowanie.
        new_intent = _format_question_intent(text, strict=False)
        if new_intent is None:  # sama prośba o formę, nie ma o co pytać
            return classification, recall.repeat(conversation)
        classification = _as_knowledge(classification, new_intent, text)
    if classification.intent in recall.INTENTS and not classification.clarification_needed:
        # D-140: z zapisanych tur, bez Raggera i LLM; oczekujące dopytanie i korekta zostają.
        conversation.misunderstanding_count = 0
        conversation.voice_fee_correction = correction
        if classification.intent == "source_request":
            return classification, recall.sources(conversation)
        return classification, recall.repeat(
            conversation, pending_question=_CORRECTION_QUESTION if correction else None
        )
    if (
        classification.route == "action"
        and not classification.clarification_needed
        and classification.intent not in FLOWS_BY_INTENT
        and products.is_howto_question(text)
    ):
        # „Jak odblokować konto?” to pytanie o wiedzę; bez flow dla tej akcji nie mówimy
        # „Tej akcji jeszcze nie obsługuję”, tylko pytamy Raggera (zapytanie z pytania klienta).
        classification = dataclasses.replace(
            classification,
            intent="banking_general",
            intents=("banking_general",),
            route="knowledge",
            search_query=None,
        )
    if classification.intent == "product_catalog" and products.is_knowledge_ask(text):
        # D-115: „wiesz coś o pożyczkach?” to wiedza (Ragger); lista tylko do wyboru produktu.
        classification = dataclasses.replace(
            classification,
            intent="banking_general",
            intents=("banking_general",),
            route="knowledge",
        )
    if classification.intent == "product_catalog" and not classification.clarification_needed:
        # D-111: lista z katalogu; oczekujące dopytanie zostaje, wybór produktu wraca do pytania.
        conversation.misunderstanding_count = 0
        pending = conversation.pending_clarification
        groups = products.catalog_groups(
            products.catalog_kinds(f"{text} {pending.question if pending else ''}")
        )
        reply = responder.product_catalog(
            groups,
            channel=conversation.channel,
            returning=pending is not None,
            as_table=products.format_request(text) == "table",
        )
        return dataclasses.replace(classification, clarification_needed=pending is not None), reply
    # Dopytanie bota czeka na slot: krótka odpowiedź uzupełnia oczekujące pytanie (D-104).
    pending = conversation.pending_clarification
    mention = products.detect(text)
    selection = mention is not None and (
        mention.pure_declaration
        or products.mentions(text).rest.strip() in {"", "a", "a moze", "chodzi o", "wybieram"}
    )
    related_answer = False
    if pending and _is_short_answer(text):
        related_answer = classification.route == "knowledge" or (
            classification.intent == "unclear"
            and (
                # „Na telefonie” po dopytaniu o logowanie nie powtarza słów bota.
                (
                    pending.classification is not None
                    and pending.classification.intent == "login_problem"
                )
                or bool(
                    re.fullmatch(r"(?:t[aoen]+ )?(?:pierwsz|drug|ostatni)\w*", text.strip(), re.I)
                )
                or any(
                    word[:4] in pending.bot_text.casefold()
                    for word in re.findall(r"\w{4,}", text.casefold())
                )
            )
        )
    answers_pending = pending is not None and (selection or related_answer)
    if answers_pending or classification.route in {"action", "escalation"}:
        conversation.pending_clarification = None
    question_text = text
    if pending is not None and answers_pending:
        question_text = f"{pending.question} {text}"[:_MAX_PENDING_CHARS]
        if (
            pending.classification is not None
            and pending.classification.route == "knowledge"
            and (selection or classification.intent == "unclear")
        ):
            classification = dataclasses.replace(
                pending.classification, search_query=question_text, clarification_needed=False
            )
    if answers_pending and classification.intent == "fees_question":
        # Czynność opłaty padła zwykle w pierwotnym pytaniu („Konto za Zero” jej nie powtarza).
        # Kolejność: to, co klient właśnie powiedział, wygrywa z pierwotnym pytaniem.
        said_now = local_slots("fees_question", products.mentions(text).rest)
        classification = dataclasses.replace(
            classification,
            slots={
                **classification.slots,
                **local_slots("fees_question", question_text),
                **{k: v for k, v in said_now.items() if k.startswith("fee_")},
            },
        )
    # D-106: produkt sesji tylko z jawnej, jednoznacznej wypowiedzi o jednym produkcie.
    conversation.mentioned_products = []
    if mention is not None:
        conversation.product_id = mention.product.product_id
        conversation.product_source = {
            "kind": "explicit_utterance",
            "turn": len(conversation.turns),
            "product_id": mention.product.product_id,
        }
        if mention.pure_declaration and not answers_pending:
            conversation.misunderstanding_count = 0
            declared = Classification(intent="product_declared", route="meta")
            return declared, responder.Reply(sentences=products.acknowledge(mention.product))
    else:
        said = products.mentions(text)
        # Ogólna karta jako odpowiedź na dopytanie nie zapętla dopytania: scalone pytanie
        # idzie dalej, a bramka D-106 (produkt / identyczna opłata) i tak rozstrzyga.
        if said.ambiguous or (said.category_only and not answers_pending):
            # Dwa produkty / ogólna karta: nie zwijamy w jeden i nie zostawiamy poprzedniego.
            conversation.product_id = None
            conversation.product_source = None
            conversation.mentioned_products = [
                *(p.product_id for p in said.products),
                *([products.GENERIC_DEBIT_CARD] if said.generic_card else []),
            ]
        elif conversation.product_id is None and (
            named := _confirmed_bot_product(conversation, text)
        ):
            # P1 e348ce97: bot nazwał produkt, klient potwierdził („taką kartę mam”).
            conversation.product_id = named.product_id
            conversation.product_source = {
                "kind": "bot_named_confirmed",
                "turn": len(conversation.turns),
                "product_id": named.product_id,
            }
    if (
        classification.intent in {"unclear", "connection_check"}
        and len(classification.intents) <= 1
        and pending is None
        and (_is_knowledge_follow_up(conversation, text) or _is_noisy_follow_up(conversation, text))
    ):
        # „A jakie to są kwoty?” po odpowiedzi z dokumentów to dopytanie, nie niezrozumienie.
        classification = _as_knowledge(classification, "banking_general", text)
    if (debug := get_collector()) is not None:
        debug.set_product(
            session_product_id=conversation.product_id,
            source=conversation.product_source,
            mentioned=list(conversation.mentioned_products),
            hint=str(classification.slots.get("product_hint") or "") or None,
            answered_pending=answers_pending,
        )
    if (recalled := _recall_from_conversation(conversation, text)) is not None:
        # D-164: pytanie o to, co klient sam powiedział — z rozmowy, bez wyszukiwarki.
        conversation.misunderstanding_count = 0
        return Classification(intent="conversation_recall", route="meta", confidence=1), recalled
    if classification.intent == "unclear" and len(classification.intents) <= 1:
        conversation.misunderstanding_count += 1
        if pending is not None and conversation.channel == "voice":
            # D-111/D-112: odpowiedź na dopytanie o produkt nierozpoznana (np. błąd STT) —
            # zamiast „nie dosłyszałem” bez kontekstu podaj krótką listę do wyboru.
            groups = products.catalog_groups(products.catalog_kinds(pending.question))
            return classification, responder.clarify_pending_voice(groups)
        return classification, responder.clarify_unclear(
            channel=conversation.channel, transcript=text
        )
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
    local_clarify = (
        None
        if _COMPARE_ALL.search(text)
        else _fee_clarification(
            conversation, classification, retrieve_first=deps.answerer is not None
        )
    )
    if local_clarify is not None:
        _remember_clarification(conversation, question_text, local_clarify, classification)
        return dataclasses.replace(classification, clarification_needed=True), local_clarify
    if knowledge_started is not None:
        knowledge_started.set()
    product = products.PRODUCTS.get(conversation.product_id or "")
    latency.classification = classification
    query = await _knowledge_query(
        conversation, question_text, classification, product, deps, latency, prefetch
    )
    if query is None:
        return classification, responder.clarify_search()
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
    if product is not None and _trip_variant(conversation) is not None:
        question += f" [z rozmowy: klient jedzie {TRIP_ABROAD}; kwoty podaj dla tego wariantu]"
    if pending is not None and question_text != text:
        question += f" [dopytanie bota: {pending.bot_text}; odpowiedź klienta: {text}]"
    if _search_text(question_text).casefold() not in query.casefold():
        # D-163: wyszukiwarka dostała przepisane pytanie (nie wariant A), model je też widzi
        # (przejęzyczenie „przelewy w bankomatach” nie może przesłonić trafnych dokumentów).
        question += f" [pytanie uzupełnione o kontekst: {query}]"
    reply = await _answer_from_knowledge(
        query,
        deps,
        conversation.channel,
        latency,
        system_prompt=prompt_override,
        product=product,
        question=question,
        fee_keys=_fee_evidence_keys(classification)
        if classification.intent == "fees_question"
        else None,
        history=history,
        retry_query=_fee_retry_query(classification, product),
        groups=_search_groups(conversation, deps),
        plain_query=_search_text(question_text),
    )
    if (reply.knowledge_answer or {}).get("needs_clarification"):
        classification = dataclasses.replace(classification, clarification_needed=True)
        _remember_clarification(conversation, question_text, reply, classification)
    return classification, reply


_PASSIVE_ACKS = frozenset({"aha", "ach", "mhm", "rozumiem"})
_REFUSAL = re.compile(
    r"(?:no )?(?:nie|nie,? dziękuję|dziękuję,? nie|nie trzeba|nie chcę|nie teraz|raczej nie"
    r"|nie,? nie trzeba|nie,? dzięki|dzięki,? nie)",
    re.IGNORECASE,
)
_OVERDUE_FACTOR = 3
_CORRECTION_QUESTION = "Czy chodziło o przelew?"
_MAX_PENDING_CHARS = 500
_MAX_QUERY_CHARS = 500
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


def _is_refusal(text: str) -> bool:
    return _REFUSAL.fullmatch(text.strip(" .!?")) is not None


def _search_text(text: str) -> str:
    """Pytanie do wyszukiwania: słowa o formie („w tabelce”) nie należą do zapytania Raggera."""
    plain = " ".join(text.split())
    if products.format_request(plain) is not None and (bare := products.without_format(plain)):
        plain = bare
    return redact_for_search(plain)[:_MAX_QUERY_CHARS]


def _is_short_answer(text: str) -> bool:
    """Krótka wypowiedź bez pytajnika to odpowiedź na dopytanie, nie nowe pytanie."""
    return "?" not in text and 0 < len(text.split()) <= _SHORT_ANSWER_WORDS


def _remember_clarification(
    conversation: Conversation,
    question: str,
    reply: responder.Reply,
    classification: Classification,
) -> None:
    if conversation.pending_clarification is not None:
        # A side question may itself need clarification. Keep the original open request.
        return
    conversation.pending_clarification = PendingClarification(
        question=question,
        bot_text=" ".join(reply.sentences)[:_MAX_PENDING_CHARS],
        classification=classification,
    )


# D-154: „dla każdego konta”, „wszystkich kart” to prośba o zestawienie, nie brak produktu.
_COMPARE_ALL = re.compile(
    r"\b(?:dla\s+)?(?:ka[żz]d\w+|wszystk\w+)\s+(?:kont|kart|produkt|taryf|pakiet)\w*"
    r"|\bzestawieni\w+|\bporównaj\w*",
    re.IGNORECASE,
)


def _format_question_intent(text: str, *, strict: bool = True) -> str | None:
    """Intencja merytoryczna dla „format + nowe pytanie”; `None`, gdy nie ma czego szukać.

    `strict`: wymagamy co najmniej dwóch słów treści po odjęciu słów o formie.
    """
    if products.format_request(text) is None:
        return None
    content = products.without_format(text).split()
    if len(content) < (2 if strict else 1):
        return None
    return "fees_question" if products.is_fee_wording(text) else "banking_general"


_VOICE_FORM_WORDS = re.compile(
    r"\b(?:pokaż|pokaz|wypisz\w*|wyświetl|wyswietl|wypunktuj\w*|zestawieni\w*)\b", re.IGNORECASE
)
_VOICE_FORM_MAX_WORDS = 6


def _is_voice_form_request(text: str) -> bool:
    """Krótka wypowiedź z prośbą o formę („pokaż”, „w tabelce”) — w głosie to „przeczytaj”."""
    if not 0 < len(text.split()) <= _VOICE_FORM_MAX_WORDS:
        return False
    return products.format_request(text) is not None or bool(_VOICE_FORM_WORDS.search(text))


def _as_knowledge(classification: Classification, intent: str, text: str) -> Classification:
    return dataclasses.replace(
        classification,
        intent=intent,
        intents=(intent,),
        route="knowledge",
        clarification_needed=False,
        search_query=None,
        slots=local_slots(intent, text),
    )


async def _reformat(
    conversation: Conversation, text: str, deps: TurnDeps
) -> responder.Reply | None:
    """D-154/D-159: przeformatowanie najnowszej odpowiedzi z treścią pasującą do prośby.

    `None` = nie ma czego przeformatować (sama odmowa, dopytanie, brak odpowiedzi): wołający
    traktuje prośbę jak nowe pytanie. Odmowy nie są przeformatowywane ani powtarzane.
    """
    if conversation.channel == "voice":
        # D-161: głos nie ma formy — ta sama treść zwykłymi zdaniami, bez odmowy i bez tłumaczeń.
        previous = recall.content_answer_for(conversation, text)
        if previous is None:
            return None
        return responder.Reply(
            sentences=[plain_markdown(previous.text)], citations=recall.turn_hits(previous)
        )
    if deps.answerer is None:
        return recall.repeat(conversation)
    previous = recall.content_answer_for(conversation, text)
    if previous is None:
        return None
    reply = await asyncio.to_thread(
        deps.answerer.reformat, redact_for_search(previous.text, keep_urls=True), text
    )
    if reply.answer_trace and reply.answer_trace.get("abstain_reason") is not None:
        # Odrzucenie przez strażnika: bezpieczniej powtórzyć tę samą odpowiedź z treścią.
        return recall.repeat_turn(previous)
    return dataclasses.replace(reply, citations=recall.turn_hits(previous))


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
        knowledge_answer=routed.knowledge_answer,
        latency_ms=payload or None,
    )


# Stawka zależy wprost od produktu (prowadzenie konta, wymiana karty) albo nie wiadomo,
# o jaką opłatę chodzi — G1 id 6, 9, 10: dowolny fragment z kwotą wyglądał na odpowiedź.
_PRODUCT_DEPENDENT_FEE_TOPICS = frozenset({"account", "card_replacement"})


def _fee_clarification(
    conversation: Conversation, classification: Classification, *, retrieve_first: bool = False
) -> responder.Reply | None:
    """D-106: dopytujemy, gdy opłata zależy od produktu, a klient go nie wskazał.

    D-164 (`retrieve_first`, jest model odpowiedzi): dla opłaty za konto/kartę/wymianę karty
    i dla tematu nieustalonego („kantor internetowy”) nie dopytujemy przed wyszukiwaniem —
    model dostaje dokumenty i podaje warianty („to zależy od karty: …”) albo nazywa brak.
    Katalog produktów jest PKO-specyficzny, więc produkt nazwany przez klienta (np. „Konto
    Bursztyn” w grupie simplybot) bywa dla niego niewidoczny; ocenia go model. Przewalutowanie
    i wypłata poza EOG (D-112) zostają przy dopytaniu."""
    if classification.intent != "fees_question":
        return None
    if conversation.mentioned_products:
        ids = conversation.mentioned_products
        names = [products.PRODUCTS[i].name for i in ids if i != products.GENERIC_DEBIT_CARD]
        return responder.clarify_which_product(
            names, generic_card=products.GENERIC_DEBIT_CARD in ids
        )
    slots = classification.slots
    if conversation.product_id or slots.get("product_id"):
        return None
    hint = products.PRODUCTS.get(str(slots.get("product_hint", "")))
    topic = slots.get("fee_topic")
    details = set(str(slots.get("fee_detail", "")).split(","))
    if retrieve_first and (
        (topic is None and not slots.get("fee_detail")) or topic in _PRODUCT_DEPENDENT_FEE_TOPICS
    ):
        return None
    if topic is None and not slots.get("fee_detail"):
        return responder.clarify_fee()
    if "currency_conversion" in details:
        return responder.clarify_product(hint.name if hint else None)
    if topic == "atm" and "outside_eea" in details:
        return responder.clarify_product(hint.name if hint else None)
    if topic in _PRODUCT_DEPENDENT_FEE_TOPICS:
        return responder.clarify_product(hint.name if hint else None)
    return (
        None  # reszta po wyszukaniu: wyjątek tylko, gdy opłata identyczna we wszystkich produktach
    )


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


_CONFIRMATION = re.compile(
    r"\b(?:tak|taką|taka|tę|tą|ten|właśnie|dokładnie|zgadza się|mam|chodzi o)\b", re.IGNORECASE
)
_NEGATION = re.compile(r"\b(?:nie|żadn\w*)\b", re.IGNORECASE)
_FOLLOW_UP_CUES = re.compile(
    r"\b(?:jak\w*|ile|kt[oó]r\w*|co|czy|pokaż|wszystk\w*|wariant\w*|kwot\w*|zakres\w*|limit\w*"
    r"|szczegół\w*|więcej|dokładn\w*|policz\w*|oblicz\w*|sum\w*|razem|łącznie"
    # D-164: „a dla innych / pozostałych kont?” (także z literówką) to dopytanie o warianty.
    r"|inn\w+|pozostał\w+|reszt\w+)\b",
    re.IGNORECASE,
)
_MAX_CONFIRMATION_WORDS = 12
_THANKS = re.compile(r"dzi[ęe]k", re.IGNORECASE)
_AFFIRM = re.compile(
    r"(?:no\s+)?(?:tak|poprosz[ęe]|chętnie|dawaj|oczywiście)\b[\s,.!]*", re.IGNORECASE
)
_DECLINE_LEAD = re.compile(r"nie[.,!]\s+(?=\S)", re.IGNORECASE)
_OFFER_QUESTION = re.compile(r"(?:czy|chcesz|chciał\w*)\b[^?]*\?$", re.IGNORECASE)
_CLIENT_PRODUCT = re.compile(
    r"(?i:\bmam\s+)((?i:konto|kart[aęy]|rachunek)(?:\s+[A-ZŻŹĆĄŚĘŁÓŃ]\w*)+)"
)
_CAPITALISED_NAME = re.compile(r"\b(?:konto|kontem|kart[aęy]|rachunek)\s+[A-ZŻŹĆĄŚĘŁÓŃ]\w+")


def _offer_from_reply(reply: object, conversation: Conversation) -> str | None:
    """D-166: propozycja = pole `offer` modelu albo ostatnie zdanie-pytanie odpowiedzi z wiedzy."""
    answer = getattr(reply, "knowledge_answer", None) or {}
    if offer := str(answer.get("offer") or "").strip():
        return offer
    sentences = list(getattr(reply, "sentences", ()) or ())
    if (
        answer
        and conversation.pending_clarification is None
        and sentences
        and _OFFER_QUESTION.fullmatch(last := str(sentences[-1]).strip())
    ):
        return last
    return None


def _is_affirmation(text: str) -> bool:
    """Krótka zgoda, ewentualnie z deklaracją produktu („Tak, mam Konto Bursztyn Plus.”)."""
    if "?" in text or len(text.split()) > _MAX_CONFIRMATION_WORDS or _NEGATION.search(text):
        return False
    head = _AFFIRM.match(text.strip())
    if head is None:
        return False
    rest = text.strip()[head.end() :]
    return not rest or _CLIENT_PRODUCT.search(rest) is not None or rest.lower().startswith("mam")


def _affirm_with_topic(text: str) -> str | None:
    """„Tak, natychmiastowe przelewy” → sam temat; „Tak” i „Tak, mam Konto X” zostają zgodą."""
    plain = text.strip()
    head = _AFFIRM.match(plain)
    rest = plain[head.end() :].strip() if head else ""
    if not rest or _NEGATION.search(rest) or _is_affirmation(plain) or "mam" in rest.lower():
        return None
    return rest


def _decline_with_question(text: str) -> str | None:
    """„Nie. jeżeli zrobiłem pięć, to ile zapłacę?” → samo nowe pytanie."""
    head = _DECLINE_LEAD.match(text.strip())
    if head is None:
        return None
    rest = text.strip()[head.end() :].strip()
    return rest if "?" in rest or len(rest.split()) >= 3 else None


_THANKS_ONLY = re.compile(
    r"(?:(?:ok|okej|dobrze|dobra|super|świetnie|no|jasne|aha)[\s,.!]+)*"
    r"(?:dzi[ęe]k\w*|dziekuje|dzieki)(?:\s+(?:bardzo|wielkie|serdecznie|ci|za\s+\w+))*",
    re.IGNORECASE,
)
_FAREWELL_ONLY = re.compile(
    r"(?:nie[\s,.]+)?(?:dzi[ęe]k\w*[\s,.]+)?(?:to\s+(?:wszystko|tyle)|nic\s+więcej)"
    r"(?:[\s,.]+dzi[ęe]k\w*)?|nie[\s,.]+dzi[ęe]k\w*(?:\s+bardzo)?|do\s+widzenia",
    re.IGNORECASE,
)


def _closing_intent(text: str) -> str | None:
    """D-167: „dzięki”, „ok dzięki” → thanks; „nie, dziękuję”, „to wszystko” → goodbye."""
    plain = text.strip(" .!").strip()
    if not plain or "?" in plain:
        return None
    if _FAREWELL_ONLY.fullmatch(plain):
        return "goodbye"
    return "thanks" if _THANKS_ONLY.fullmatch(plain) else None


def _previous_client_question(conversation: Conversation) -> str | None:
    """Pytanie klienta sprzed ostatniej odpowiedzi bota (temat, w którym padła propozycja)."""
    seen_current = False
    after_bot = False
    for turn in reversed(conversation.turns):
        if turn.role == "user" and not seen_current:
            seen_current = True
        elif seen_current and turn.role == "bot":
            after_bot = True
        elif seen_current and after_bot and turn.role == "user" and turn.intent != "live_speech":
            return turn.text
    return None


def _accepted_question(conversation: Conversation, offer: str, answer: str) -> str:
    """D-167: „Tak, mam Konto X” = temat poprzedniego pytania klienta + produkt."""
    if _CLIENT_PRODUCT.search(answer) and (topic := _previous_client_question(conversation)):
        return _with_client_product(conversation, topic)
    return _with_client_product(conversation, offer)


def _client_product_kwargs(
    conversation: Conversation, product: products.Product | None
) -> dict[str, str]:
    """D-167: produkt, który klient sam nazwał („mam Konto X”), idzie do rewrite także w głosie
    (Gemini Live) i po wielu turach; produkt z katalogu ma pierwszeństwo."""
    named = None if product is not None else _client_product(conversation)
    return {"client_product": named} if named else {}


def _client_product(conversation: Conversation) -> str | None:
    """Produkt, który klient sam nazwał („mam Konto Bursztyn Plus”) — także poza katalogiem."""
    for turn in reversed(conversation.turns):
        if turn.role == "user" and (found := _CLIENT_PRODUCT.search(turn.text)):
            return found.group(1).strip()
    return None


def _with_client_product(conversation: Conversation, question: str) -> str:
    named = _client_product(conversation)
    if named is None or named.casefold() in question.casefold():
        return question
    return f"{question} Klient ma {named}."[:_MAX_PENDING_CHARS]


_ABROAD = re.compile(
    r"austri|za\s+granic|zagranic|włoch|francj|niemc|hiszpani|czech|słowacj|szwajcari|grecj"
    r"|chorwacj|turcj|egipt|alp(?:y|ach)\b",
    re.IGNORECASE,
)
_DOMESTIC = re.compile(r"\bw\s+polsce\b|\bkrajow\w*|\bw\s+kraju\b", re.IGNORECASE)
TRIP_ABROAD = "za granicą"


def _last_bot_turn(conversation: Conversation) -> StoredTurn | None:
    return next(
        (t for t in reversed(conversation.turns) if t.role == "bot" and t.intent != "live_speech"),
        None,
    )


def _confirmed_bot_product(conversation: Conversation, text: str) -> products.Product | None:
    """Produkt, który bot nazwał w ostatniej odpowiedzi, a klient krótko potwierdził."""
    if (
        len(text.split()) > _MAX_CONFIRMATION_WORDS
        or not _CONFIRMATION.search(text)
        or _NEGATION.search(text)
    ):
        return None
    last = _last_bot_turn(conversation)
    if last is None:
        return None
    if _CAPITALISED_NAME.search(text):
        return None  # D-166: klient sam nazwał konto — nie podstawiamy produktu z katalogu
    named = products.mentions(last.text)
    if len(named.products) != 1 or named.generic_card:
        return None
    product = named.products[0]
    # D-166: pełna nazwa produktu, nie sam człon („Konto Bursztyn Junior” ≠ „PKO Junior”).
    full = {products.normalize(a) for a in (product.name, *product.aliases) if " " in a.strip()}
    norm = f" {products.normalize(last.text)} "
    return product if any(f" {a} " in norm for a in full) else None


_RECALL_AGE_Q = re.compile(
    r"\bile\s+(?:ja\s+)?(?:mam|mia[łl]e[mś]|mia[łl]am)\s+lat\b", re.IGNORECASE
)
_AGE_SAID = re.compile(r"\b(\d{1,3})\s+lat(?:a)?\b", re.IGNORECASE)


def _recall_from_conversation(conversation: Conversation, text: str) -> responder.Reply | None:
    """D-164: wiek, który klient podał wcześniej w rozmowie. Tylko to, co powiedział;
    bez zgadywania i bez dokumentów (dane z rozmowy, nie z regulaminów)."""
    if not _RECALL_AGE_Q.search(text):
        return None
    for turn in reversed(conversation.turns):
        if turn.role == "user" and (found := _AGE_SAID.search(turn.text)):
            return responder.Reply(
                sentences=[f"Z rozmowy wynika, że ma Pan/Pani {found.group(1)} lat."]
            )
    return responder.Reply(sentences=["W tej rozmowie nie padł Pana/Pani wiek."])


def _is_knowledge_follow_up(conversation: Conversation, text: str) -> bool:
    """Krótkie pytanie dopytujące zaraz po odpowiedzi z dokumentów (nie powitanie, nie „dzięki”)."""
    last = _last_bot_turn(conversation)
    if last is None or not (last.knowledge_answer or last.citations):
        return False
    return len(text.split()) <= _MAX_CONFIRMATION_WORDS and bool(_FOLLOW_UP_CUES.search(text))


_LINE_CHECK = re.compile(r"\b(?:halo|słychać|słyszy\w*|jesteś tam|jest tam|połączeni\w*)\b", re.I)
_NOISY_FOLLOW_UP_WORDS = 8
_FOLLOW_UP_LEAD = re.compile(r"(?:a|i|no|ale|to)\b", re.IGNORECASE)


def _is_noisy_follow_up(conversation: Conversation, text: str) -> bool:
    """D-167: zniekształcone przez ASR krótkie dopytanie („Assepa?”, „a przylewem je-- na tych
    miastowe?”) po odpowiedzi z dokumentów idzie przez rewrite z historią; „halo”, „słychać
    mnie?” zostają sprawdzeniem łącza."""
    last = _last_bot_turn(conversation)
    if last is None or not (last.knowledge_answer or last.citations):
        return False
    words = text.split()
    if not words or len(words) > _NOISY_FOLLOW_UP_WORDS or _LINE_CHECK.search(text):
        return False
    if _closing_intent(text) is not None:
        return False
    return "?" in text or bool(_FOLLOW_UP_LEAD.match(text.strip()))


def _trip_variant(conversation: Conversation) -> str | None:
    """Wariant z rozmowy: klient jedzie za granicę (Austria) — kwoty „w Polsce” byłyby błędne.

    Rozstrzyga najnowsza wypowiedź klienta, która mówi o kraju wyjazdu albo o Polsce.
    """
    for turn in reversed(conversation.turns):
        if turn.role != "user":
            continue
        if _ABROAD.search(turn.text):
            return TRIP_ABROAD
        if _DOMESTIC.search(turn.text):
            return None
    return None


_FOLLOWUP_LEAD = re.compile(
    r"^(?:(?:dobra|ok|okej|no|a|i|tak|jasne|rozumiem|super|dzięki)[,.!]?\s+)*"
    r"(?:a\s+(?:co\s+z|jak|ile|gdzie|kiedy|czy|w|na|przez|po|dla|bez|u|z)\b|"
    r"(?:w|na|przez|po|dla|bez|u)\s+\S)",
    re.IGNORECASE,
)
_FOLLOWUP_PRONOUN = re.compile(r"\b(?:to|tam|tego|tym|tak)\b", re.IGNORECASE)
_FILLERS = re.compile(r"^(?:(?:dobra|ok|okej|no|tak|jasne|rozumiem|super|dzięki)[,.!]?\s+)+", re.I)
_MAX_FOLLOWUP_WORDS = 8


def _merge_followup(original: str, conversation: Conversation) -> str | None:
    """Deterministyczne zapytanie dla kontynuacji, gdy przepisanie modelem zawiodło.

    „Jak zablokować kartę?” + „Dobra, a w aplikacji mobilnej?” → „Jak zablokować kartę
    w aplikacji mobilnej?”. Tylko krótkie wypowiedzi o budowie kontynuacji; inaczej `None`.
    """
    words = original.split()
    if not 1 <= len(words) <= _MAX_FOLLOWUP_WORDS:
        return None
    dialog = [t for t in conversation.turns if t.intent != "live_speech"]
    previous, skip = "", False
    for turn in reversed(dialog[:-1]):
        if turn.role == "bot":
            skip = turn.intent in recall.INTENTS  # „powtórz” to nie pytanie do kontynuacji
        elif not skip:
            previous = turn.text
            break
    previous = redact_for_search(" ".join(previous.split()))
    if not any(ch.isalpha() for ch in _REDACTION_MARKERS.sub("", previous)):
        return None
    bare = _FILLERS.sub("", original).strip(" ?!.,")
    if not (
        _FOLLOWUP_LEAD.match(original) or (len(words) <= 3 and _FOLLOWUP_PRONOUN.search(original))
    ):
        return None
    detail = re.sub(r"^a\s+(?:(?:co\s+z|jak)\s+)?", "", bare, flags=re.I).strip()
    if not detail:
        return None
    merged = f"{previous.rstrip(' ?!.')} {detail}?"
    return merged[:_MAX_QUERY_CHARS]


@dataclass(frozen=True)
class _RewritePrefetch:
    """Przepisanie pytania uruchomione równolegle z klasyfikacją (jego czas chowa się za nią)."""

    original: str
    product_id: str | None
    task: asyncio.Task[tuple[str | None, str | None]]
    deadline: float

    def matches(self, original: str, product: products.Product | None) -> bool:
        return self.original == original and self.product_id == (
            product.product_id if product is not None else None
        )


def _start_rewrite_prefetch(
    conversation: Conversation, text: str, deps: TurnDeps
) -> _RewritePrefetch | None:
    """Rewrite zależy od pytania, kontekstu i produktu, nie od klasyfikacji — startuje od razu.

    Pomijamy dopytanie (pytanie jest sklejane z pending po klasyfikacji). Gdy po klasyfikacji
    pytanie lub produkt są inne albo trasa nie jest wiedzą, wynik jest odrzucany.
    """
    rewriter = deps.query_rewriter
    if rewriter is None or conversation.pending_clarification is not None:
        return None
    original = _search_text(text)
    if not any(ch.isalpha() for ch in original):
        return None
    loop = asyncio.get_running_loop()
    mention = products.detect(text)
    product = (
        mention.product
        if mention is not None
        else products.PRODUCTS.get(conversation.product_id or "")
    )
    dialog = [t for t in conversation.turns if t.intent != "live_speech"]
    context = [(turn.role, turn.text) for turn in dialog[:-1]]
    extra = _client_product_kwargs(conversation, product)

    async def run() -> tuple[str | None, str | None]:
        try:
            return await asyncio.to_thread(
                rewriter.rewrite_checked, original, context, product, **extra
            )
        except Exception:
            return None, "error"

    return _RewritePrefetch(
        original,
        product.product_id if product is not None else None,
        asyncio.create_task(run()),
        loop.time() + rewriter.timeout_s + 0.5,
    )


async def _knowledge_query(
    conversation: Conversation,
    question_text: str,
    classification: Classification,
    product: products.Product | None,
    deps: TurnDeps,
    latency: TurnLatencyMs,
    prefetch: _RewritePrefetch | None = None,
) -> str | None:
    """D-110: zapytanie do Raggera z pytania klienta (przepisanie), z fallbackami.

    1. przepisanie modelem (kontekst + produkt sesji); 2. zredagowane pytanie klienta + nazwa
    produktu (wariant A); 3. ostatnia deska: `search_query` z klasyfikacji (tylko stub).
    """
    loop = asyncio.get_running_loop()
    original = _search_text(question_text)
    rewriter = deps.query_rewriter
    rewritten: str | None = None
    reason: str | None = "disabled"
    latency_ms: int | None = None
    if rewriter is not None and any(ch.isalpha() for ch in original):
        # Bez dubli STT/TTS z Gemini Live (`live_speech`); bieżące pytanie to ostatnia tura.
        dialog = [t for t in conversation.turns if t.intent != "live_speech"]
        context = [(turn.role, turn.text) for turn in dialog[:-1]]
        extra = _client_product_kwargs(conversation, product)
        started = loop.time()
        latency.enter("rewrite", loop=loop)
        with observation("rewrite", input={"question": original, "context": context}) as span:
            try:
                if prefetch is not None and prefetch.matches(original, product):
                    # Wywołanie ruszyło razem z klasyfikacją: czekamy tylko na resztę limitu.
                    remaining = prefetch.deadline - loop.time()
                    rewritten, reason = await asyncio.wait_for(
                        asyncio.shield(prefetch.task), timeout=max(remaining, 0.001)
                    )
                else:
                    rewritten, reason = await asyncio.wait_for(
                        asyncio.to_thread(
                            rewriter.rewrite_checked, original, context, product, **extra
                        ),
                        timeout=rewriter.timeout_s + 0.5,
                    )
            except TimeoutError:
                reason = "timeout"
            except Exception:
                reason = "error"
            if span is not None:
                span.output = rewritten
                span.metadata["fallback_reason"] = reason if rewritten is None else None
        latency_ms = elapsed_ms(started, loop=loop)
        latency.rewrite_ms = latency_ms
        latency.leave()
    if (
        rewriter is not None
        and rewritten is None
        and (merged := _merge_followup(original, conversation)) is not None
    ):
        # Rewrite padł, a wypowiedź to kontynuacja („a w aplikacji?”): złóż zapytanie z
        # poprzedniego pytania klienta i doprecyzowania, zamiast szukać samego ogonka.
        rewritten, reason = merged, f"{reason or 'unknown'}:followup_merge"
    if rewritten is not None:
        query: str | None = rewritten
    elif any(ch.isalpha() for ch in _REDACTION_MARKERS.sub("", original)):
        # Wariant A: samo pytanie klienta (zredagowane) + nazwa produktu sesji.
        query = original
        if product is not None and not products.names_product(original, product):
            query = f"{product.name} {original}"
        elif (
            product is None
            and (named := _client_product(conversation))
            and named.casefold() not in query.casefold()
        ):
            query = f"{query} {named}"
    else:
        query = _safe_search_query(classification)
        reason = reason or "no_question_text"
    if (
        query is not None
        and product is not None
        and _trip_variant(conversation) is not None
        and "granic" not in query.casefold()
    ):
        query = f"{query} ({TRIP_ABROAD})"
    if (collector := get_collector()) is not None:
        collector.set_query_rewrite(
            original=original,
            rewrite=rewritten,
            latency_ms=latency_ms,
            fallback=rewritten is None,
            fallback_reason=None if rewritten is not None else reason,
            query=query,
            model=(rewriter.model or "default") if rewriter is not None else None,
            reasoning_effort=REWRITE_REASONING_EFFORT if rewriter is not None else None,
        )
    return query


def _fee_evidence_keys(classification: Classification) -> tuple[str, ...]:
    slots = classification.slots
    details = tuple(k for k in str(slots.get("fee_detail", "")).split(",") if k)
    return (*details, str(slots.get("fee_topic", "")))


def _fee_retry_query(
    classification: Classification, product: products.Product | None
) -> str | None:
    """Drugie, allowlistowe zapytanie o opłatę produktu (tylko stałe frazy, bez tekstu klienta)."""
    if classification.intent != "fees_question" or product is None:
        return None
    slots = {k: v for k, v in classification.slots.items() if k != "product_id"}
    return safe_query(slots, product_id=product.product_id)


async def _search_missing_product_evidence(
    result: SearchResult,
    groups: list[str],
    deps: TurnDeps,
    channel: Literal["text", "voice"],
    product: products.Product,
    fee_keys: tuple[str, ...],
    retry_query: str,
) -> SearchResult:
    """Ragger rankuje semantycznie: zapytanie z pytania klienta bywa, że pomija fragment taryfy
    produktu. Bez dowodu opłaty w dokumencie produktu szukamy drugi raz stałą frazą i scalamy."""
    recognized = tuple(k for k in fee_keys if k in products.DETAIL_EVIDENCE)
    if not recognized or products.has_product_fee_evidence(result, product, recognized):
        return result
    try:
        extra = await asyncio.wait_for(
            deps.knowledge.search(
                retry_query,
                groups=groups,
                top_k=FEES_SEARCH_K,
                trace_id=uuid.uuid4().hex,
            ),
            timeout=knowledge_limit_s(deps.settings, channel),
        )
    except Exception:  # dodatkowe wyszukiwanie nie może psuć odpowiedzi z pierwszego
        return result
    if extra.status != "ok":
        return result
    # Dokładamy tylko fragmenty produktu z dowodem opłaty: reszta to szum (D-110).
    seen = {(h.doc_id, h.text) for h in result.hits}
    found = [
        h
        for h in extra.hits
        if (h.doc_id, h.text) not in seen
        and products.has_product_fee_evidence(
            SearchResult(status="ok", hits=[h]), product, recognized
        )
    ]
    if not found:
        return result
    return dataclasses.replace(result, hits=[*result.hits, *found], status="ok")


async def _answer_from_knowledge(
    query: str,
    deps: TurnDeps,
    channel: Literal["text", "voice"],
    latency: TurnLatencyMs,
    *,
    system_prompt: str | None = None,
    product: products.Product | None = None,
    question: str | None = None,
    fee_keys: tuple[str, ...] | None = None,
    history: str = "",
    retry_query: str | None = None,
    groups: list[str] | None = None,
    plain_query: str | None = None,
) -> responder.Reply:
    groups = groups or list(KNOWLEDGE_GROUPS)
    # Ragger tylko znajduje dokumenty; do odpowiadającego idzie do answer_max_docs z nich.
    answer_k = deps.settings.answer_max_docs
    search_k = answer_k if fee_keys is None else max(FEES_SEARCH_K, answer_k)
    loop = asyncio.get_running_loop()
    collector = get_collector()
    if collector is not None:
        collector.set_ragger_request(
            endpoint=SEARCH_PATH,
            query=query,
            groups=groups,
            top_k=search_k,
        )
    ragger_started = loop.time()
    latency.enter("ragger", loop=loop)
    timed_out = False
    search_error: str | None = None
    try:
        result = await asyncio.wait_for(
            deps.knowledge.search(
                query,
                groups=groups,
                top_k=search_k,
                trace_id=uuid.uuid4().hex,
            ),
            timeout=knowledge_limit_s(deps.settings, channel),
        )
    except TimeoutError:
        logger.warning("knowledge search timed out", extra={"stage": "ragger_search"})
        result = SearchResult(status="unavailable")
        timed_out = True
        search_error = "timeout"
    except Exception:
        # Awaria klienta wiedzy nie może przerwać rozmowy; treść wypowiedzi nie trafia do logu.
        logger.warning("knowledge search failed", extra={"stage": "ragger_search"})
        result = SearchResult(status="unavailable")
        search_error = "unavailable"
    if (
        product is not None
        and plain_query
        and plain_query != query
        and any(ch.isalpha() for ch in plain_query)
        and result.status in ("ok", "no_evidence")
        and not result.hits
    ):
        # Produkt sesji doklejony do pytania ogólnego (BLIK, e-bilety) bywa, że zeruje trafienia:
        # drugi raz szukamy samego pytania klienta, bez produktu.
        try:
            plain = await asyncio.wait_for(
                deps.knowledge.search(
                    plain_query, groups=groups, top_k=search_k, trace_id=uuid.uuid4().hex
                ),
                timeout=knowledge_limit_s(deps.settings, channel),
            )
        except Exception:
            plain = None
        if plain is not None and plain.status == "ok" and plain.hits:
            result = plain
    if (
        fee_keys is not None
        and product is not None
        and retry_query
        and retry_query != query
        and result.status in ("ok", "no_evidence")
    ):
        result = await _search_missing_product_evidence(
            result, groups, deps, channel, product, fee_keys, retry_query
        )
    latency.ragger_ms = elapsed_ms(ragger_started, loop=loop)
    latency.leave()
    logger.info(
        "knowledge search done",
        extra={"stage": "ragger_search", "status": result.status, "duration_ms": latency.ragger_ms},
    )
    search_error = search_error or result.error
    budget_exceeded = bool(getattr(result, "budget_exceeded", False))
    over_ms = latency.ragger_ms - int(deps.settings.budget_knowledge_s * 1000)
    if over_ms > 0 and result.status != "unavailable":
        # Miękki budżet (D-103): odpowiedź i tak powstaje; informacja tylko diagnostyczna.
        latency.ragger_over_budget_ms = over_ms
        budget_exceeded = True
        logger.warning("knowledge budget exceeded", extra={"stage": "ragger_search"})
    if collector is not None:
        collector.set_ragger_response(
            raw=result.raw_response,
            hits=[
                {
                    "doc_id": hit.doc_id,
                    "title": hit.title,
                    "locator": hit.locator,
                    "score": hit.score,
                    "p_yes": hit.p_yes,
                }
                for hit in result.hits
            ],
            status=result.status,
            latency_ms=latency.ragger_ms,
            timeout=timed_out,
            budget_exceeded=budget_exceeded,
            error=search_error,
        )
    if timed_out:
        return responder.not_found_in_time("ragger")
    if fee_keys is not None:
        result = products.prefer_detail_hits(result, fee_keys)
    result = products.prefer_product_hits(result, product, fee_keys or ())
    general_tariff = fee_keys is not None and products.uses_general_tariff(result, product)
    if len(result.hits) > answer_k:
        result = dataclasses.replace(result, hits=result.hits[:answer_k])
    if collector is not None:
        collector.set_ragger_filtered_hits(
            [
                {
                    "doc_id": hit.doc_id,
                    "title": hit.title,
                    "locator": hit.locator,
                    "score": hit.score,
                    "p_yes": hit.p_yes,
                }
                for hit in result.hits
            ]
        )
    if deps.answerer is not None:
        if collector is not None:
            prompt_lookup = getattr(deps.answerer, "prompt_for", None)
            if system_prompt is not None:
                prompt_text = system_prompt
            elif callable(prompt_lookup):
                prompt_text = str(prompt_lookup(channel))
            else:
                prompt_text = None
            if prompt_text:
                collector.add_prompt(
                    kind="answerer",
                    text=with_answer_rules(prompt_text, channel),
                    prompt_id=f"answerer:{channel}",
                    profile_id=collector.dialog_state.get("profile_id"),
                )
        llm_started = loop.time()
        latency.enter("answer_llm", loop=loop)
        sink = _sentence_sink.get()
        titles = [hit.title for hit in result.hits]
        # Prefiks „Podaję stawkę z ogólnego TOiP…” wychodzi przed treścią, więc bez streamingu.
        stream = sink is not None and not general_tariff
        on_sentence = None
        drafts: dict[str, Any] = {}
        if stream and sink is not None:
            target = sink
            if channel == "text":  # D-165: głos zostaje na zdaniach (TTS)
                drafts["on_draft"] = target.draft

            def on_sentence(sentence: str) -> None:
                target.put(speak_sentence(sentence, titles) if channel == "voice" else sentence)

        reply = await asyncio.to_thread(
            deps.answerer.answer,
            result,
            question or query,
            channel=channel,
            system_prompt=system_prompt,
            history=history,
            on_sentence=on_sentence,
            **drafts,
        )
        latency.llm_ms = elapsed_ms(llm_started, loop=loop)
        latency.leave()
        if collector is not None and reply.answer_trace is not None:
            trace = dict(reply.answer_trace)
            # D-150: model odpowiedzi w Debug (None = domyślny klienta, czyli czat).
            model_for = getattr(deps.answerer, "model_for", None)
            trace["llm_model"] = (model_for(channel) if callable(model_for) else None) or MODEL
            if (
                trace.get("abstain_reason") == "model_declined"
                and product is not None
                and product.markers
                and result.hits
                and not any(products.is_product_doc(h, product) for h in result.hits)
            ):
                # Wszystkie dokumenty dla modelu dotyczą innego produktu niż w sesji.
                trace["abstain_reason"] = "wrong_product"
                trace["detail"] = f"brak dokumentów produktu: {product.name}"
            collector.set_answer(trace)
    else:
        reply = responder.from_knowledge(result)
    if general_tariff and product is not None and reply.citations:
        reply = dataclasses.replace(
            reply,
            sentences=[
                "Podaję stawkę z ogólnego TOiP; dokument nie potwierdza jej "
                f"osobno dla {product.name}.",
                *reply.sentences,
            ],
        )
    if channel == "voice":
        reply = speakable(reply, [hit.title for hit in result.hits])
    # Operator widzi surową odpowiedź Raggera także przy no_evidence (final + zapis tury).
    return dataclasses.replace(reply, ragger_response=result.raw_response)
