"""D-148: klient nie widzi kodu błędu; przyczyna dostawcy trafia do śladu Debug i logu."""

import logging
from typing import Any

import httpx
import pytest
from bot_core import responder
from bot_core.answer import KnowledgeAnswerer
from bot_core.knowledge import SearchResult
from bot_core.openrouter import OpenRouterClient

from .test_bot_core_answer import HIT

CLIENT_TEXT = [
    "Przepraszam, nie mogę teraz wykonać tego polecenia.",
    "Za moment skontaktuje się z Tobą konsultant.",
]


def _reply(handler: Any) -> responder.Reply:
    client = OpenRouterClient("sk-or-synthetic-key", transport=httpx.MockTransport(handler))
    return KnowledgeAnswerer(client).answer(SearchResult("ok", [HIT]), "ile kosztuje wypłata?")


def _error(status: int, message: str = "") -> Any:
    def handler(_request: httpx.Request) -> httpx.Response:
        body = {"error": {"message": message}} if message else {}
        return httpx.Response(status, json=body, headers={"x-secret-header": "nope"})

    return handler


def test_payment_required_gives_client_no_code_and_debug_the_402_cause() -> None:
    reply = _reply(_error(402, "Insufficient credits. Add more at openrouter.ai/credits"))

    assert reply.sentences == CLIENT_TEXT
    assert "provider_error" not in " ".join(reply.sentences)
    assert reply.knowledge_answer == {"failure_reason": "provider_error"}
    trace = reply.answer_trace
    assert trace is not None
    assert trace["abstain_reason"] == "provider_error"
    assert trace["detail"].startswith("openrouter 402: insufficient credits")


@pytest.mark.parametrize(
    ("handler", "abstain", "detail"),
    [
        (_error(429), "provider_error", "openrouter 429: rate limited"),
        (_error(503), "provider_error", "openrouter 503: server error"),
    ],
)
def test_other_http_errors_give_same_client_text_and_their_own_category(
    handler: Any, abstain: str, detail: str
) -> None:
    reply = _reply(handler)

    assert reply.sentences == CLIENT_TEXT
    assert reply.answer_trace is not None
    assert reply.answer_trace["abstain_reason"] == abstain
    assert reply.answer_trace["detail"] == detail


def test_timeout_gives_same_client_text_and_timeout_category() -> None:
    def slow(_request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow")

    reply = _reply(slow)

    assert reply.sentences == CLIENT_TEXT
    assert reply.answer_trace is not None
    assert reply.answer_trace["abstain_reason"] == "timeout"
    assert reply.answer_trace["detail"] == "timeout"


def test_provider_message_is_truncated_and_never_carries_the_api_key() -> None:
    reply = _reply(_error(400, "bad key sk-or-synthetic-key " + "x" * 500))

    assert reply.answer_trace is not None
    detail = reply.answer_trace["detail"]
    assert "sk-or-synthetic-key" not in detail
    assert "nope" not in detail
    assert len(detail.partition(" — ")[2]) <= 200


def test_provider_failure_is_logged_as_warning_with_category(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.WARNING, logger="bot_core.openrouter"):
        _reply(_error(402))

    assert any("openrouter 402: insufficient credits" in r.getMessage() for r in caplog.records)
    assert all("sk-or-synthetic-key" not in r.getMessage() for r in caplog.records)


def test_technical_problem_never_puts_reason_in_client_text() -> None:
    reply = responder.technical_problem(reason="flow_start")

    assert reply.sentences == CLIENT_TEXT
    assert (reply.knowledge_answer or {})["failure_reason"] == "flow_start"
