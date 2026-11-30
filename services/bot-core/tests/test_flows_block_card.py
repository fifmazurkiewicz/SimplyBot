"""Flow block_card: prepare → zgoda → commit (CORE-06, R-04, ADR 0001 §4)."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from bot_core.bank_client import HttpBankClient, PromptSafeResult
from bot_core.conversations import Conversation
from bot_core.flows import FlowEngine, FlowStateStore
from bot_core.flows.types import CardOption, FlowState
from mock_bank.config import Settings as BankSettings
from mock_bank.main import create_app as create_bank_app


@pytest.fixture()
def bank_settings(tmp_path: Path) -> BankSettings:
    return BankSettings(
        _env_file=None,
        token="test-mock-bank-token",
        database_path=str(tmp_path / "bank.sqlite"),
        confirmation_ttl_s=300.0,
    )


def _conversation(persona_id: str = "pers_marek") -> Conversation:
    return Conversation(
        conversation_id="conv-flow-1",
        channel="text",
        persona_id=persona_id,
        profile_id=None,
        owner_account_id="test-owner",
    )


async def _engine(
    bank_settings: BankSettings,
    *,
    confirmation_ttl_s: float = 300.0,
    clock: Callable[[], float] | None = None,
) -> tuple[FlowEngine, httpx.AsyncClient]:
    bank_app = create_bank_app(bank_settings)
    transport = httpx.ASGITransport(app=bank_app)
    http = httpx.AsyncClient(transport=transport, base_url="http://mock-bank")
    client = HttpBankClient(
        http,
        base_url="http://mock-bank",
        token="test-mock-bank-token",
        timeout_s=2.0,
    )
    engine = FlowEngine(
        client,
        FlowStateStore(),
        confirmation_ttl_s=confirmation_ttl_s,
        tool_timeout_s=2.0,
        clock=clock,
    )
    return engine, http


def test_happy_path_single_card_prepare_confirm_commit(bank_settings: BankSettings) -> None:
    async def run() -> None:
        engine, http = await _engine(bank_settings)
        async with http:
            conv = _conversation("pers_marek")
            start = await engine.start_flow("card_lost_stolen", conv)
            assert start.active is True
            assert "0012" in start.sentences[0]
            assert "Czy mam to zrobić" in start.sentences[0]
            state = engine.store.get(conv.conversation_id)
            assert state is not None
            assert state.confirmation_id is not None
            assert state.confirmation_id not in start.sentences[0]

            done = await engine.continue_flow(conv, "tak")
            assert done is not None
            assert done.active is False
            assert "0012" in done.sentences[0]
            assert "zastrzeż" in done.sentences[0].lower() or "Zastrzeg" in done.sentences[0]

            listed = await engine._bank.call_tool(
                "list_cards",
                conversation_id=conv.conversation_id,
                persona_id=conv.persona_id,
            )
            assert listed.ok and listed.data_for_code is not None
            assert "*0012" in listed.for_prompt or "0012" in listed.for_prompt
            card = next(c for c in listed.data_for_code["cards"] if c["last4"] == "0012")
            assert card["status"] == "blocked"

    asyncio.run(run())


def test_multi_card_select_by_last4_then_confirm(bank_settings: BankSettings) -> None:
    async def run() -> None:
        engine, http = await _engine(bank_settings)
        async with http:
            conv = _conversation("pers_lena")
            start = await engine.start_flow("card_lost_stolen", conv)
            assert start.active is True
            assert "4321" in start.sentences[0]
            assert "8765" in start.sentences[0]

            ask = await engine.continue_flow(conv, "4321")
            assert ask is not None
            assert "4321" in ask.sentences[0]
            assert "Czy mam to zrobić" in ask.sentences[0]
            state = engine.store.get(conv.conversation_id)
            assert state is not None
            assert state.confirmation_id is not None
            assert state.confirmation_id not in "".join(ask.sentences)

            done = await engine.continue_flow(conv, "potwierdzam")
            assert done is not None
            assert done.active is False
            listed = await engine._bank.call_tool(
                "list_cards",
                conversation_id=conv.conversation_id,
                persona_id=conv.persona_id,
            )
            assert listed.data_for_code is not None
            by_last4 = {c["last4"]: c["status"] for c in listed.data_for_code["cards"]}
            assert by_last4["4321"] == "blocked"
            assert by_last4["8765"] == "active"

    asyncio.run(run())


def test_refusal_does_not_commit(bank_settings: BankSettings) -> None:
    async def run() -> None:
        engine, http = await _engine(bank_settings)
        async with http:
            conv = _conversation("pers_marek")
            await engine.start_flow("card_lost_stolen", conv)
            refused = await engine.continue_flow(conv, "nie")
            assert refused is not None
            assert refused.active is False
            assert "nie zastrzegam" in refused.sentences[0].lower()

            listed = await engine._bank.call_tool(
                "list_cards",
                conversation_id=conv.conversation_id,
                persona_id=conv.persona_id,
            )
            assert listed.data_for_code is not None
            assert listed.data_for_code["cards"][0]["status"] == "active"

    asyncio.run(run())


def test_ttl_expiry_blocks_commit(bank_settings: BankSettings) -> None:
    async def run() -> None:
        now = {"t": 1_000.0}

        def clock() -> float:
            return now["t"]

        engine, http = await _engine(bank_settings, confirmation_ttl_s=10.0, clock=clock)
        async with http:
            conv = _conversation("pers_marek")
            await engine.start_flow("card_lost_stolen", conv)
            now["t"] = 1_020.0  # po lokalnym TTL
            expired = await engine.continue_flow(conv, "tak")
            assert expired is not None
            msg = expired.sentences[0].lower()
            assert "czas" in msg or "potwierdzenie" in msg

            listed = await engine._bank.call_tool(
                "list_cards",
                conversation_id=conv.conversation_id,
                persona_id=conv.persona_id,
            )
            assert listed.data_for_code is not None
            assert listed.data_for_code["cards"][0]["status"] == "active"

    asyncio.run(run())


def test_not_owner_prepare_via_public_continue_flow(bank_settings: BankSettings) -> None:
    """IND-REV-05: not_owner przez continue_flow (bez prywatnego _prepare_block)."""

    async def run() -> None:
        engine, http = await _engine(bank_settings)
        async with http:
            conv = _conversation("pers_marek")
            # Stan selecting_card z cudzą kartą w lokalnej liście — bank odrzuci prepare.
            engine.store.put(
                FlowState(
                    flow_id="block_card",
                    intent="card_lost_stolen",
                    conversation_id=conv.conversation_id,
                    persona_id=conv.persona_id,
                    phase="selecting_card",
                    cards=[
                        CardOption(
                            card_ref="c_k7f3a",
                            card_type="debit",
                            last4="4321",
                            status="active",
                        )
                    ],
                )
            )
            reply = await engine.continue_flow(conv, "4321")
            assert reply is not None
            assert reply.active is False
            msg = reply.sentences[0].lower()
            assert "nie mogę" in msg or "karcie" in msg

    asyncio.run(run())


def test_invalid_state_already_blocked_via_public_continue_flow(
    bank_settings: BankSettings,
) -> None:
    async def run() -> None:
        engine, http = await _engine(bank_settings)
        async with http:
            conv = _conversation("pers_marek")
            await engine.start_flow("card_lost_stolen", conv)
            await engine.continue_flow(conv, "tak")

            # Stale lista „active” po zablokowaniu — prepare przez continue_flow → invalid_state.
            engine.store.put(
                FlowState(
                    flow_id="block_card",
                    intent="card_lost_stolen",
                    conversation_id=conv.conversation_id,
                    persona_id=conv.persona_id,
                    phase="selecting_card",
                    cards=[
                        CardOption(
                            card_ref="c_m0012",
                            card_type="debit",
                            last4="0012",
                            status="active",
                        )
                    ],
                )
            )
            reply = await engine.continue_flow(conv, "0012")
            assert reply is not None
            assert reply.active is False
            msg = reply.sentences[0].lower()
            assert "zablokowana" in msg or "zastrzeżona" in msg

    asyncio.run(run())


def test_bank_side_confirmation_expired_blocks_commit(
    tmp_path: Path,
) -> None:
    """IND-REV-05: TTL banku wygasa przy żywym TTL lokalnym → confirmation_expired."""

    async def run() -> None:
        bank_settings = BankSettings(
            _env_file=None,
            token="test-mock-bank-token",
            database_path=str(tmp_path / "bank-exp.sqlite"),
            confirmation_ttl_s=0.05,
        )
        engine, http = await _engine(bank_settings, confirmation_ttl_s=300.0)
        async with http:
            conv = _conversation("pers_marek")
            await engine.start_flow("card_lost_stolen", conv)
            await asyncio.sleep(0.12)
            expired = await engine.continue_flow(conv, "tak")
            assert expired is not None
            msg = expired.sentences[0].lower()
            assert "czas" in msg or "potwierdzenie" in msg

            listed = await engine._bank.call_tool(
                "list_cards",
                conversation_id=conv.conversation_id,
                persona_id=conv.persona_id,
            )
            assert listed.data_for_code is not None
            assert listed.data_for_code["cards"][0]["status"] == "active"

    asyncio.run(run())


def test_commit_idempotent_via_bank(bank_settings: BankSettings) -> None:
    async def run() -> None:
        engine, http = await _engine(bank_settings)
        async with http:
            conv = _conversation("pers_marek")
            await engine.start_flow("card_lost_stolen", conv)
            state = engine.store.get(conv.conversation_id)
            assert state is not None and state.confirmation_id is not None
            cid = state.confirmation_id

            first = await engine._bank.call_tool(
                "block_card",
                conversation_id=conv.conversation_id,
                persona_id=conv.persona_id,
                body={"confirmation_id": cid},
                phase="commit",
            )
            second = await engine._bank.call_tool(
                "block_card",
                conversation_id=conv.conversation_id,
                persona_id=conv.persona_id,
                body={"confirmation_id": cid},
                phase="commit",
            )
            assert first.ok is True and second.ok is True
            assert first.data_for_code == second.data_for_code

    asyncio.run(run())


def test_confirmation_id_never_leaks_into_sentences(bank_settings: BankSettings) -> None:
    async def run() -> None:
        engine, http = await _engine(bank_settings)
        async with http:
            conv = _conversation("pers_lena")
            start = await engine.start_flow("card_lost_stolen", conv)
            select = await engine.continue_flow(conv, "8765")
            assert select is not None
            state = engine.store.get(conv.conversation_id)
            assert state is not None and state.confirmation_id
            blob = " ".join(start.sentences + select.sentences)
            assert state.confirmation_id not in blob
            assert "conf_" not in blob

    asyncio.run(run())


def test_unclear_consent_keeps_awaiting(bank_settings: BankSettings) -> None:
    async def run() -> None:
        engine, http = await _engine(bank_settings)
        async with http:
            conv = _conversation("pers_marek")
            await engine.start_flow("card_lost_stolen", conv)
            unclear = await engine.continue_flow(conv, "może później zobaczymy")
            assert unclear is not None
            assert unclear.active is True
            assert "tak" in unclear.sentences[0].lower()

            listed = await engine._bank.call_tool(
                "list_cards",
                conversation_id=conv.conversation_id,
                persona_id=conv.persona_id,
            )
            assert listed.data_for_code is not None
            assert listed.data_for_code["cards"][0]["status"] == "active"

    asyncio.run(run())


class _CommitThenLoseResponseBank:
    """REV-05/R-10: commit dochodzi do banku, odpowiedź ginie → GET → committed."""

    def __init__(self, inner: HttpBankClient) -> None:
        self._inner = inner
        self.commit_attempts = 0
        self.confirmation_gets = 0

    async def call_tool(
        self,
        name: str,
        *,
        conversation_id: str,
        persona_id: str,
        body: dict[str, Any] | None = None,
        phase: str | None = None,
    ) -> PromptSafeResult:
        if name == "block_card" and phase == "commit":
            self.commit_attempts += 1
            await self._inner.call_tool(
                name,
                conversation_id=conversation_id,
                persona_id=persona_id,
                body=body,
                phase=phase,
            )
            await asyncio.sleep(10)
        return await self._inner.call_tool(
            name,
            conversation_id=conversation_id,
            persona_id=persona_id,
            body=body,
            phase=phase,
        )

    async def get_confirmation(
        self,
        confirmation_id: str,
        *,
        conversation_id: str,
        persona_id: str,
    ) -> PromptSafeResult:
        self.confirmation_gets += 1
        return await self._inner.get_confirmation(
            confirmation_id,
            conversation_id=conversation_id,
            persona_id=persona_id,
        )


def test_commit_timeout_after_bank_success_reconciles_via_get(
    bank_settings: BankSettings,
) -> None:
    """REV-04/05: bank wykonał commit, odpowiedź zginęła → GET committed → sukces."""

    async def run() -> None:
        bank_app = create_bank_app(bank_settings)
        transport = httpx.ASGITransport(app=bank_app)
        async with httpx.AsyncClient(transport=transport, base_url="http://mock-bank") as http:
            inner = HttpBankClient(
                http,
                base_url="http://mock-bank",
                token="test-mock-bank-token",
                timeout_s=2.0,
            )
            bank = _CommitThenLoseResponseBank(inner)
            # Timeout musi być wystarczający na list/prepare/commit HTTP (CI ASGI),
            # a jednocześnie krótszy niż sleep(10) po udanym commitcie w wrapperze.
            engine = FlowEngine(
                bank,
                FlowStateStore(),
                tool_timeout_s=0.5,
            )
            conv = _conversation("pers_marek")
            start = await engine.start_flow("card_lost_stolen", conv)
            assert start.active is True
            reply = await engine.continue_flow(conv, "tak")
            assert reply is not None
            assert reply.active is False
            assert "zastrzegłam" in reply.sentences[0].lower()
            assert bank.commit_attempts == 1
            assert bank.confirmation_gets == 1

            listed = await inner.call_tool(
                "list_cards",
                conversation_id=conv.conversation_id,
                persona_id=conv.persona_id,
            )
            assert listed.data_for_code is not None
            assert listed.data_for_code["cards"][0]["status"] == "blocked"

    asyncio.run(run())


def test_parallel_tak_and_nie_yield_one_consistent_outcome(
    bank_settings: BankSettings,
) -> None:
    """REV-03: wyścig tak/nie — jeden commit w audycie banku, bez sprzecznych odpowiedzi."""

    async def run() -> None:
        engine, http = await _engine(bank_settings)
        try:
            conv = _conversation("pers_marek")
            await engine.start_flow("card_lost_stolen", conv)
            yes_r, no_r = await asyncio.gather(
                engine.continue_flow(conv, "tak"),
                engine.continue_flow(conv, "nie"),
            )
            outcomes = [r for r in (yes_r, no_r) if r is not None]
            assert outcomes
            blocked_msgs = [r for r in outcomes if "zastrzegłam" in r.sentences[0].lower()]
            refused_msgs = [r for r in outcomes if "nie zastrzegam" in r.sentences[0].lower()]
            # Wyklucz sprzeczne odpowiedzi w tej samej parze tur.
            assert not (blocked_msgs and refused_msgs)
            assert len(blocked_msgs) <= 1
            assert len(refused_msgs) <= 1

            audit = await http.get(
                "/v1/audit",
                headers={
                    "Authorization": "Bearer test-mock-bank-token",
                    "X-Conversation-Id": conv.conversation_id,
                    "X-Persona-Id": conv.persona_id,
                },
            )
            assert audit.status_code == 200
            commits_ok = [
                e
                for e in audit.json()["data"]["entries"]
                if e.get("tool") == "block_card"
                and e.get("phase") == "commit"
                and e.get("outcome") == "ok"
            ]
            listed = await engine._bank.call_tool(
                "list_cards",
                conversation_id=conv.conversation_id,
                persona_id=conv.persona_id,
            )
            assert listed.data_for_code is not None
            status = listed.data_for_code["cards"][0]["status"]
            if blocked_msgs:
                assert len(commits_ok) == 1
                assert status == "blocked"
            else:
                assert len(commits_ok) == 0
                assert status == "active"
        finally:
            await http.aclose()

    asyncio.run(run())


class _CommitThenReadTimeoutTransport(httpx.AsyncBaseTransport):
    """Commit dochodzi do ASGI banku, potem ReadTimeout — ścieżka ToolCallError/R-10."""

    def __init__(self, app: Any) -> None:
        self._inner = httpx.ASGITransport(app=app)
        self.commit_attempts = 0

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        response = await self._inner.handle_async_request(request)
        if request.url.path.rstrip("/").endswith("/commit"):
            self.commit_attempts += 1
            await response.aread()
            raise httpx.ReadTimeout("lost after commit", request=request)
        return response


def test_commit_read_timeout_after_bank_success_reconciles_via_get(
    bank_settings: BankSettings,
) -> None:
    """IND-REV-05: httpx.ReadTimeout po udanym commit → GET committed, bez retry."""

    async def run() -> None:
        bank_app = create_bank_app(bank_settings)
        transport = _CommitThenReadTimeoutTransport(bank_app)
        async with httpx.AsyncClient(transport=transport, base_url="http://mock-bank") as http:
            client = HttpBankClient(
                http,
                base_url="http://mock-bank",
                token="test-mock-bank-token",
                timeout_s=2.0,
            )
            engine = FlowEngine(client, FlowStateStore(), tool_timeout_s=2.0)
            conv = _conversation("pers_marek")
            await engine.start_flow("card_lost_stolen", conv)
            reply = await engine.continue_flow(conv, "tak")
            assert reply is not None
            assert reply.active is False
            assert "zastrzegłam" in reply.sentences[0].lower()
            assert transport.commit_attempts == 1

            listed = await client.call_tool(
                "list_cards",
                conversation_id=conv.conversation_id,
                persona_id=conv.persona_id,
            )
            assert listed.data_for_code is not None
            assert listed.data_for_code["cards"][0]["status"] == "blocked"

            audit = await http.get(
                "/v1/audit",
                headers={
                    "Authorization": "Bearer test-mock-bank-token",
                    "X-Conversation-Id": conv.conversation_id,
                    "X-Persona-Id": conv.persona_id,
                },
            )
            commits_ok = [
                e
                for e in audit.json()["data"]["entries"]
                if e.get("tool") == "block_card"
                and e.get("phase") == "commit"
                and e.get("outcome") == "ok"
            ]
            assert len(commits_ok) == 1

    asyncio.run(run())


def test_second_tak_after_completed_does_not_recommit(
    bank_settings: BankSettings,
) -> None:
    async def run() -> None:
        engine, http = await _engine(bank_settings)
        try:
            conv = _conversation("pers_marek")
            await engine.start_flow("card_lost_stolen", conv)
            first = await engine.continue_flow(conv, "tak")
            assert first is not None and "zastrzegłam" in first.sentences[0].lower()
            second = await engine.continue_flow(conv, "tak")
            # Po completed stan wyczyszczony — druga tura nie kontynuuje flow.
            assert second is None
        finally:
            await http.aclose()

    asyncio.run(run())
