"""Klient mock-banku: PromptSafeResult, nagłówki, allowlista (ADR 0001 §4, CORE-07)."""

from __future__ import annotations

import asyncio
from pathlib import Path

import httpx
import pytest
import yaml  # type: ignore[import-untyped]
from bot_core.bank_client import FakeBankClient, HttpBankClient, PromptSafeResult, ToolCallError
from bot_core.config import Settings
from bot_core.main import create_app
from fastapi.testclient import TestClient
from mock_bank.config import Settings as BankSettings
from mock_bank.main import create_app as create_bank_app


@pytest.fixture()
def bank_settings(tmp_path: Path) -> BankSettings:
    return BankSettings(
        _env_file=None,
        token="test-mock-bank-token",
        database_path=str(tmp_path / "bank.sqlite"),
    )


def test_http_bank_client_returns_prompt_safe_result_without_secrets_in_for_prompt(
    bank_settings: BankSettings,
) -> None:
    """REV-01: call_tool → PromptSafeResult; for_prompt zamaskowany, data_for_code dla logiki."""

    async def run() -> None:
        bank_app = create_bank_app(bank_settings)
        transport = httpx.ASGITransport(app=bank_app)
        async with httpx.AsyncClient(transport=transport, base_url="http://mock-bank") as http:
            client = HttpBankClient(
                http,
                base_url="http://mock-bank",
                token="test-mock-bank-token",
                timeout_s=2.0,
            )

            lena = await client.call_tool(
                "list_cards",
                conversation_id="conv-1",
                persona_id="pers_lena",
            )
            marek = await client.call_tool(
                "list_cards",
                conversation_id="conv-1",
                persona_id="pers_marek",
            )

        assert isinstance(lena, PromptSafeResult)
        assert lena.ok is True and marek.ok is True
        assert lena.data_for_code is not None and marek.data_for_code is not None
        lena_last4 = {c["last4"] for c in lena.data_for_code["cards"]}
        marek_last4 = {c["last4"] for c in marek.data_for_code["cards"]}
        assert lena_last4 == {"4321", "8765"}
        assert marek_last4 == {"0012"}
        assert lena_last4.isdisjoint(marek_last4)

        assert "*4321" in lena.for_prompt
        assert "4111" not in lena.for_prompt

    asyncio.run(run())


def test_http_bank_client_requires_auth_headers(bank_settings: BankSettings) -> None:
    async def run() -> None:
        bank_app = create_bank_app(bank_settings)
        transport = httpx.ASGITransport(app=bank_app)
        async with httpx.AsyncClient(transport=transport, base_url="http://mock-bank") as http:
            client = HttpBankClient(
                http,
                base_url="http://mock-bank",
                token="wrong-token",
                timeout_s=2.0,
            )
            with pytest.raises(ToolCallError):
                await client.call_tool(
                    "list_cards", conversation_id="conv-1", persona_id="pers_lena"
                )

    asyncio.run(run())


def test_fake_bank_client_returns_prompt_safe_fixture_cards() -> None:
    async def run() -> None:
        client = FakeBankClient()
        result = await client.call_tool(
            "list_cards", conversation_id="conv-1", persona_id="pers_lena"
        )
        assert isinstance(result, PromptSafeResult)
        assert result.ok is True
        assert result.data_for_code is not None
        assert "*4321" in result.for_prompt
        assert "pin" not in result.for_prompt.lower()

        for persona_id, last4 in (
            ("pers_anna", "5544"),
            ("pers_tomasz", "8821"),
        ):
            other = await client.call_tool(
                "list_cards", conversation_id="conv-1", persona_id=persona_id
            )
            assert other.ok is True
            assert other.data_for_code is not None
            assert {c["last4"] for c in other.data_for_code["cards"]} == {last4}

    asyncio.run(run())


def test_bank_client_rejects_unknown_tool_name_and_phase() -> None:
    """REV-06: allowlista nazw narzędzi i faz."""

    async def run() -> None:
        client = FakeBankClient()
        with pytest.raises(ToolCallError, match="tool"):
            await client.call_tool(
                "../audit",
                conversation_id="conv-1",
                persona_id="pers_lena",
            )
        with pytest.raises(ToolCallError, match="phase"):
            await client.call_tool(
                "block_card",
                conversation_id="conv-1",
                persona_id="pers_lena",
                phase="../../x",
            )

    asyncio.run(run())


def test_http_bank_client_maps_timeout_to_tool_call_error() -> None:
    """REV-10: timeout httpx → ToolCallError bez ciała odpowiedzi."""

    async def run() -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("slow", request=request)

        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport, base_url="http://mock-bank") as http:
            client = HttpBankClient(
                http,
                base_url="http://mock-bank",
                token="tok",
                timeout_s=0.01,
            )
            with pytest.raises(ToolCallError, match="transport"):
                await client.call_tool("list_cards", conversation_id="c", persona_id="pers_lena")

    asyncio.run(run())


def test_http_bank_client_maps_4xx_error_code_without_response_body() -> None:
    async def run() -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                404,
                json={"ok": False, "error": {"code": "not_found", "message": "secret-body"}},
            )

        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport, base_url="http://mock-bank") as http:
            client = HttpBankClient(
                http,
                base_url="http://mock-bank",
                token="tok",
                timeout_s=2.0,
            )
            with pytest.raises(ToolCallError) as exc_info:
                await client.call_tool("list_cards", conversation_id="c", persona_id="pers_lena")
            msg = str(exc_info.value)
            assert "not_found" in msg
            assert "secret-body" not in msg

    asyncio.run(run())


def test_fake_bank_client_cards_match_mock_bank_seed() -> None:
    """REV-07: FakeBankClient zgodny z seed.yaml."""
    seed_path = (
        Path(__file__).resolve().parents[2]
        / "mock-bank"
        / "src"
        / "mock_bank"
        / "data"
        / "seed.yaml"
    )
    seed = yaml.safe_load(seed_path.read_text(encoding="utf-8"))
    expected: dict[str, set[tuple[str, str, str, str]]] = {}
    for card in seed["cards"]:
        expected.setdefault(card["customer_id"], set()).add(
            (card["card_ref"], card["card_type"], str(card["last4"]), card["status"])
        )

    async def run() -> None:
        client = FakeBankClient()
        for persona_id, cards in expected.items():
            result = await client.call_tool(
                "list_cards", conversation_id="c", persona_id=persona_id
            )
            assert result.ok and result.data_for_code is not None
            got = {
                (c["card_ref"], c["card_type"], c["last4"], c["status"])
                for c in result.data_for_code["cards"]
            }
            assert got == cards

    asyncio.run(run())


def test_create_app_with_mock_bank_url_attaches_http_client_without_lifespan(
    tmp_path: Path,
) -> None:
    """REV-07: przy URL od razu HttpBankClient, nie Fake (nawet bez lifespan)."""
    app = create_app(
        Settings(
            _env_file=None,
            environment="test",
            knowledge_client="fake",
            mock_bank_url="http://127.0.0.1:9",
            mock_bank_token="tok",
            accounts_db_path=str(tmp_path / "accounts.sqlite"),
        )
    )
    assert type(app.state.bank_client).__name__ == "HttpBankClient"
    # TestClient bez with — nadal Http, nie Fake
    client = TestClient(app, raise_server_exceptions=False)
    assert type(client.app.state.bank_client).__name__ == "HttpBankClient"  # type: ignore[attr-defined]
