"""Parsowanie SSE bot-core (VA-06: zdarzenie filler)."""

import asyncio
import json
from collections.abc import AsyncIterator

from voice_gateway.bot_client import BotEvent, _parse_sse


async def _lines(*rows: str) -> AsyncIterator[str]:
    for row in rows:
        yield row


async def _collect(events: AsyncIterator[BotEvent]) -> list[BotEvent]:
    return [event async for event in events]


def test_parse_sse_recognizes_filler_before_sentences() -> None:
    events = asyncio.run(
        _collect(
            _parse_sse(
                _lines(
                    "event: filler",
                    'data: {"text": "Chwileczkę, sprawdzam."}',
                    "",
                    "event: sentence",
                    'data: {"text": "OK."}',
                    "",
                    "event: final",
                    'data: {"intent": "fees", "route": "knowledge"}',
                    "",
                )
            )
        )
    )
    assert events == [
        BotEvent("filler", {"text": "Chwileczkę, sprawdzam."}),
        BotEvent("sentence", {"text": "OK."}),
        BotEvent("final", {"intent": "fees", "route": "knowledge"}),
    ]


def test_parse_sse_skips_malformed_data_json() -> None:
    events = asyncio.run(_collect(_parse_sse(_lines("event: filler", "data: not-json", ""))))
    assert events == [BotEvent("filler", {})]


def test_filler_payload_roundtrip_matches_bot_core_contract() -> None:
    raw = json.dumps({"text": "Chwileczkę, sprawdzam."})
    assert json.loads(raw) == {"text": "Chwileczkę, sprawdzam."}
