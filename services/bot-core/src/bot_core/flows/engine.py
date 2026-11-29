"""Silnik stanów: start_flow / continue_flow; jedyny caller commit (ADR 0001 §4)."""

from __future__ import annotations

import asyncio
import logging
import re
import time
from collections.abc import Callable
from typing import Any

from bot_core.bank_client import BankClient, ToolCallError
from bot_core.conversations import Conversation
from bot_core.flows import templates
from bot_core.flows.abandon import wants_abandon
from bot_core.flows.consent import classify_consent
from bot_core.flows.definitions import BLOCK_CARD, FLOWS_BY_INTENT
from bot_core.flows.store import FlowStateStore
from bot_core.flows.types import CardOption, FlowReply, FlowState

logger = logging.getLogger(__name__)

_LAST4 = re.compile(r"(?<!\d)(\d{4})(?!\d)")
_Clock = Callable[[], float]
_MAX_CLARIFY = 2


class FlowEngine:
    def __init__(
        self,
        bank: BankClient,
        store: FlowStateStore | None = None,
        *,
        confirmation_ttl_s: float = 300.0,
        tool_timeout_s: float = 2.0,
        clock: _Clock | None = None,
    ) -> None:
        self._bank = bank
        self._store = store or FlowStateStore()
        self._confirmation_ttl_s = confirmation_ttl_s
        self._tool_timeout_s = tool_timeout_s
        self._clock = clock or time.monotonic
        self._locks: dict[str, asyncio.Lock] = {}

    @property
    def store(self) -> FlowStateStore:
        return self._store

    def _lock_for(self, conversation_id: str) -> asyncio.Lock:
        lock = self._locks.get(conversation_id)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[conversation_id] = lock
        return lock

    async def start_flow(self, intent: str, conversation: Conversation) -> FlowReply:
        async with self._lock_for(conversation.conversation_id):
            definition = FLOWS_BY_INTENT.get(intent)
            if definition is None:
                return FlowReply(
                    sentences=(templates.unknown_flow(),),
                    intent=intent,
                    active=False,
                )
            existing = self._store.get(conversation.conversation_id)
            if existing is not None and existing.phase == "committing":
                return FlowReply(
                    sentences=(templates.processing(),),
                    intent=existing.intent,
                    active=True,
                )
            self._store.clear(conversation.conversation_id)
            if definition.id == BLOCK_CARD.id:
                return await self._start_block_card(conversation, intent)
            return FlowReply(
                sentences=(templates.unknown_flow(),),
                intent=intent,
                active=False,
            )

    async def continue_flow(self, conversation: Conversation, text: str) -> FlowReply | None:
        async with self._lock_for(conversation.conversation_id):
            state = self._store.get(conversation.conversation_id)
            if state is None or state.phase in ("completed", "cancelled", "failed"):
                if state is not None and state.phase in ("completed", "cancelled", "failed"):
                    self._store.clear(conversation.conversation_id)
                return None
            if state.phase == "committing":
                return FlowReply(
                    sentences=(templates.processing(),),
                    intent=state.intent,
                    active=True,
                )
            # REV-01/03: jawne anulowanie / zmiana tematu — bez commit (ADR 0001 §4).
            if wants_abandon(text):
                state.phase = "cancelled"
                state.error_code = "abandoned"
                self._store.put(state)
                # Odmowa zgody → refused; czysta zmiana tematu → abandoned.
                message = (
                    templates.refused()
                    if classify_consent(text) == "refuse"
                    else templates.abandoned()
                )
                return FlowReply(
                    sentences=(message,),
                    intent=state.intent,
                    active=False,
                )
            if state.phase == "selecting_card":
                return await self._on_select_card(state, text)
            if state.phase == "awaiting_confirmation":
                return await self._on_confirmation(state, text)
            return None

    async def _start_block_card(self, conversation: Conversation, intent: str) -> FlowReply:
        try:
            listed = await asyncio.wait_for(
                self._bank.call_tool(
                    "list_cards",
                    conversation_id=conversation.conversation_id,
                    persona_id=conversation.persona_id,
                ),
                timeout=self._tool_timeout_s,
            )
        except (TimeoutError, ToolCallError):
            logger.warning("list_cards failed", extra={"stage": "tool_call"})
            return FlowReply(sentences=(templates.technical(),), intent=intent, active=False)

        if not listed.ok or listed.data_for_code is None:
            return FlowReply(sentences=(templates.technical(),), intent=intent, active=False)

        cards = _active_cards(listed.data_for_code.get("cards"))
        state = FlowState(
            flow_id=BLOCK_CARD.id,
            intent=intent,
            conversation_id=conversation.conversation_id,
            persona_id=conversation.persona_id,
            phase="selecting_card",
            cards=cards,
        )
        if not cards:
            state.phase = "failed"
            state.error_code = "not_found"
            self._store.put(state)
            return FlowReply(sentences=(templates.no_cards(),), intent=intent, active=False)

        if len(cards) == 1:
            state.selected_card_ref = cards[0].card_ref
            self._store.put(state)
            return await self._prepare_block(state)

        self._store.put(state)
        return FlowReply(sentences=(templates.ask_which_card(cards),), intent=intent, active=True)

    async def _on_select_card(self, state: FlowState, text: str) -> FlowReply:
        chosen = _match_card(state.cards, text)
        if chosen is None:
            return FlowReply(
                sentences=(templates.clarify_card(),),
                intent=state.intent,
                active=True,
            )
        # Podwójna kontrola: tylko card_ref z list_cards tej rozmowy.
        if chosen.card_ref not in {c.card_ref for c in state.cards}:
            state.phase = "failed"
            state.error_code = "not_owner"
            self._store.put(state)
            return FlowReply(
                sentences=(templates.not_owner(),),
                intent=state.intent,
                active=False,
            )
        state.selected_card_ref = chosen.card_ref
        self._store.put(state)
        return await self._prepare_block(state)

    async def _prepare_block(self, state: FlowState) -> FlowReply:
        card_ref = state.selected_card_ref
        if card_ref is None or card_ref not in {c.card_ref for c in state.cards}:
            state.phase = "failed"
            state.error_code = "not_owner"
            self._store.put(state)
            return FlowReply(
                sentences=(templates.not_owner(),),
                intent=state.intent,
                active=False,
            )
        try:
            prepared = await asyncio.wait_for(
                self._bank.call_tool(
                    BLOCK_CARD.tool,
                    conversation_id=state.conversation_id,
                    persona_id=state.persona_id,
                    body={"card_ref": card_ref, "mode": BLOCK_CARD.mode},
                    phase="prepare",
                ),
                timeout=self._tool_timeout_s,
            )
        except (TimeoutError, ToolCallError):
            logger.warning("block_card prepare failed", extra={"stage": "tool_call"})
            state.phase = "failed"
            self._store.put(state)
            return FlowReply(
                sentences=(templates.technical(),),
                intent=state.intent,
                active=False,
            )

        if not prepared.ok:
            code = (prepared.error or {}).get("code", "error")
            state.phase = "failed"
            state.error_code = code
            self._store.put(state)
            if code == "not_owner":
                return FlowReply(
                    sentences=(templates.not_owner(),),
                    intent=state.intent,
                    active=False,
                )
            if code == "invalid_state":
                return FlowReply(
                    sentences=(templates.invalid_state(),),
                    intent=state.intent,
                    active=False,
                )
            return FlowReply(
                sentences=(templates.technical(),),
                intent=state.intent,
                active=False,
            )

        data = prepared.data_for_code or {}
        confirmation_id = data.get("confirmation_id")
        if not isinstance(confirmation_id, str) or not confirmation_id:
            state.phase = "failed"
            self._store.put(state)
            return FlowReply(
                sentences=(templates.technical(),),
                intent=state.intent,
                active=False,
            )
        # confirmation_id zostaje w stanie — nigdy w zdaniu do użytkownika/LLM.
        effect = data.get("effect") if isinstance(data.get("effect"), dict) else None
        card = next(c for c in state.cards if c.card_ref == card_ref)
        if effect is not None:
            effect_card = effect.get("card") if isinstance(effect.get("card"), dict) else None
            if effect_card is not None:
                effect_last4 = effect_card.get("last4")
                effect_type = effect_card.get("card_type")
                if effect_last4 != card.last4 or (
                    isinstance(effect_type, str) and effect_type != card.card_type
                ):
                    state.phase = "failed"
                    state.error_code = "effect_mismatch"
                    self._store.put(state)
                    return FlowReply(
                        sentences=(templates.technical(),),
                        intent=state.intent,
                        active=False,
                    )

        state.confirmation_id = confirmation_id
        state.effect = effect
        state.confirmation_expires_at = self._clock() + self._confirmation_ttl_s
        state.phase = "awaiting_confirmation"
        self._store.put(state)

        # REV-06: prompt z effect (albo lokalna karta po zgodności).
        prompt = (
            templates.confirm_block_from_effect(effect) if effect else templates.confirm_block(card)
        )
        return FlowReply(sentences=(prompt,), intent=state.intent, active=True)

    async def _on_confirmation(self, state: FlowState, text: str) -> FlowReply:
        expires = state.confirmation_expires_at
        if expires is not None and self._clock() > expires:
            state.phase = "cancelled"
            state.error_code = "confirmation_expired"
            self._store.put(state)
            return FlowReply(
                sentences=(templates.expired(),),
                intent=state.intent,
                active=False,
            )

        decision = classify_consent(text)
        if decision == "refuse":
            state.phase = "cancelled"
            self._store.put(state)
            return FlowReply(
                sentences=(templates.refused(),),
                intent=state.intent,
                active=False,
            )
        if decision != "affirm":
            state.clarify_attempts += 1
            if state.clarify_attempts >= _MAX_CLARIFY:
                state.phase = "cancelled"
                state.error_code = "clarify_limit"
                self._store.put(state)
                return FlowReply(
                    sentences=(templates.refused(),),
                    intent=state.intent,
                    active=False,
                )
            self._store.put(state)
            return FlowReply(
                sentences=(templates.clarify_consent(),),
                intent=state.intent,
                active=True,
            )

        # REV-03: atomowo przed pierwszym await.
        state.phase = "committing"
        self._store.put(state)
        return await self._commit_block(state)

    async def _commit_block(self, state: FlowState) -> FlowReply:
        confirmation_id = state.confirmation_id
        if not confirmation_id:
            state.phase = "failed"
            self._store.put(state)
            return FlowReply(
                sentences=(templates.technical(),),
                intent=state.intent,
                active=False,
            )

        try:
            committed = await asyncio.wait_for(
                self._bank.call_tool(
                    BLOCK_CARD.tool,
                    conversation_id=state.conversation_id,
                    persona_id=state.persona_id,
                    body={"confirmation_id": confirmation_id},
                    phase="commit",
                ),
                timeout=self._tool_timeout_s,
            )
        except (TimeoutError, ToolCallError):
            # REV-04: każdy błąd transportu/timeout commit → jednokrotny GET, bez ponowienia.
            return await self._uncertain_after_commit_timeout(state)

        if not committed.ok:
            code = (committed.error or {}).get("code", "error")
            state.phase = "failed"
            state.error_code = code
            self._store.put(state)
            if code == "confirmation_expired":
                return FlowReply(
                    sentences=(templates.expired(),),
                    intent=state.intent,
                    active=False,
                )
            if code == "not_owner":
                return FlowReply(
                    sentences=(templates.not_owner(),),
                    intent=state.intent,
                    active=False,
                )
            if code == "invalid_state":
                return FlowReply(
                    sentences=(templates.invalid_state(),),
                    intent=state.intent,
                    active=False,
                )
            return FlowReply(
                sentences=(templates.technical(),),
                intent=state.intent,
                active=False,
            )

        state.phase = "completed"
        state.last_result = committed.data_for_code
        self._store.put(state)
        last4 = _last4_from_state(state)
        return FlowReply(
            sentences=(templates.blocked_ok(last4),),
            intent=state.intent,
            active=False,
        )

    async def _uncertain_after_commit_timeout(self, state: FlowState) -> FlowReply:
        """Po timeoucie/błędzie transportu commit: raz GET confirmation (ADR 0001 §4, R-10)."""
        confirmation_id = state.confirmation_id
        if confirmation_id is None:
            state.phase = "failed"
            self._store.put(state)
            return FlowReply(
                sentences=(templates.uncertain(),),
                intent=state.intent,
                active=False,
            )
        try:
            status = await asyncio.wait_for(
                self._bank.get_confirmation(
                    confirmation_id,
                    conversation_id=state.conversation_id,
                    persona_id=state.persona_id,
                ),
                timeout=self._tool_timeout_s,
            )
        except (TimeoutError, ToolCallError):
            state.phase = "failed"
            state.error_code = "uncertain"
            self._store.put(state)
            return FlowReply(
                sentences=(templates.uncertain(),),
                intent=state.intent,
                active=False,
            )

        data = status.data_for_code
        if status.ok and data and data.get("status") == "committed":
            state.phase = "completed"
            raw_result = data.get("result")
            state.last_result = raw_result if isinstance(raw_result, dict) else data
            self._store.put(state)
            last4 = _last4_from_state(state)
            return FlowReply(
                sentences=(templates.blocked_ok(last4),),
                intent=state.intent,
                active=False,
            )

        state.phase = "failed"
        state.error_code = "uncertain"
        self._store.put(state)
        return FlowReply(
            sentences=(templates.uncertain(),),
            intent=state.intent,
            active=False,
        )


def _active_cards(raw: Any) -> list[CardOption]:
    if not isinstance(raw, list):
        return []
    out: list[CardOption] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        card_ref = item.get("card_ref")
        last4 = item.get("last4")
        card_type = item.get("card_type")
        status = item.get("status", "active")
        if not (
            isinstance(card_ref, str)
            and isinstance(last4, str)
            and isinstance(card_type, str)
            and isinstance(status, str)
        ):
            continue
        if status != "active":
            continue
        out.append(
            CardOption(
                card_ref=card_ref,
                card_type=card_type,
                last4=last4,
                status=status,
            )
        )
    return out


def _match_card(cards: list[CardOption], text: str) -> CardOption | None:
    digits = _LAST4.findall(text)
    if digits:
        last4 = digits[-1]
        matches = [c for c in cards if c.last4 == last4]
        if len(matches) == 1:
            return matches[0]
    lowered = text.lower()
    if "debet" in lowered or "debit" in lowered:
        matches = [c for c in cards if c.card_type == "debit"]
        if len(matches) == 1:
            return matches[0]
    if "kredyt" in lowered or "credit" in lowered:
        matches = [c for c in cards if c.card_type == "credit"]
        if len(matches) == 1:
            return matches[0]
    return None


def _last4_from_state(state: FlowState) -> str:
    if state.selected_card_ref:
        for card in state.cards:
            if card.card_ref == state.selected_card_ref:
                return card.last4
    if state.effect and isinstance(state.effect.get("card"), dict):
        last4 = state.effect["card"].get("last4")
        if isinstance(last4, str):
            return last4
    return "****"
