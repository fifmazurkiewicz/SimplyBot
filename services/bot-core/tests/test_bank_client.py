"""Klient mock-banku: nagłówki persony i izolacja danych (ADR 0001 §4, CORE-07)."""

import asyncio
from pathlib import Path

import httpx
import pytest
from bot_core.bank_client import FakeBankClient, HttpBankClient, ToolCallError
from bot_core.persona.masking import tool_result_for_prompt
from mock_bank.config import Settings as BankSettings  # type: ignore[import-untyped]
from mock_bank.main import create_app as create_bank_app  # type: ignore[import-untyped]


@pytest.fixture()
def bank_settings(tmp_path: Path) -> BankSettings:
    return BankSettings(
        _env_file=None,
        token="test-mock-bank-token",
        database_path=str(tmp_path / "bank.sqlite"),
    )


def test_http_bank_client_sends_persona_and_lists_only_that_customers_cards(
    bank_settings: BankSettings,
) -> None:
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

        assert lena.ok is True
        assert marek.ok is True
        assert lena.data is not None and marek.data is not None
        lena_last4 = {c["last4"] for c in lena.data["cards"]}
        marek_last4 = {c["last4"] for c in marek.data["cards"]}
        assert lena_last4 == {"4321", "8765"}
        assert marek_last4 == {"0012"}
        assert lena_last4.isdisjoint(marek_last4)

        prompt = tool_result_for_prompt(lena.data)
        assert "*4321" in prompt
        assert "4111" not in prompt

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


def test_fake_bank_client_returns_masked_fixture_cards() -> None:
    async def run() -> None:
        client = FakeBankClient()
        result = await client.call_tool(
            "list_cards", conversation_id="conv-1", persona_id="pers_lena"
        )
        assert result.ok is True
        assert result.data is not None
        prompt = tool_result_for_prompt(result.data)
        assert "*4321" in prompt
        assert "pin" not in prompt.lower()

        for persona_id, last4 in (
            ("pers_anna", "5544"),
            ("pers_tomasz", "8821"),
        ):
            other = await client.call_tool(
                "list_cards", conversation_id="conv-1", persona_id=persona_id
            )
            assert other.ok is True
            assert other.data is not None
            assert {c["last4"] for c in other.data["cards"]} == {last4}

    asyncio.run(run())
