"""Kontrakt `OpenRouterClient` (tool-calling: odpowiedzi i przepisanie pytania); bez sieci."""

import json
from decimal import Decimal
from typing import Any

import httpx
import pytest
from bot_core.openrouter import Completion, OpenRouterClient, OpenRouterError


def tool_response(arguments: dict[str, Any], **changes: Any) -> dict[str, Any]:
    return {
        "choices": [
            {
                "finish_reason": "tool_calls",
                "message": {
                    "tool_calls": [
                        {
                            "type": "function",
                            "function": {
                                "name": "classify_intents",
                                "arguments": json.dumps(arguments),
                            },
                        }
                    ]
                },
            }
        ],
        "usage": {"cost": 0.001},
        **changes,
    }


def arguments() -> dict[str, Any]:
    return {"intents": ["card_lost_stolen"]}


def call(client: OpenRouterClient, text: str = "hej") -> Completion:
    return client.complete(text, {"type": "object", "properties": {}}, "p")


def client_for(body: Any) -> OpenRouterClient:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=body))
    return OpenRouterClient("synthetic-key", transport=transport)


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"choices": []},
        tool_response(arguments(), choices=[{"finish_reason": "length"}]),
        tool_response(
            arguments(), choices=[{"finish_reason": "stop", "message": {"content": "hi"}}]
        ),
    ],
)
def test_missing_or_truncated_tool_output_is_unavailable(body: Any) -> None:
    with pytest.raises(OpenRouterError):
        call(client_for(body))


def test_missing_key_does_not_make_network_request() -> None:
    def forbidden(request: httpx.Request) -> httpx.Response:
        raise AssertionError("network must not be used")

    with pytest.raises(OpenRouterError, match="missing API key"):
        call(OpenRouterClient("", transport=httpx.MockTransport(forbidden)))


def test_timeout_is_sanitized_and_never_retried() -> None:
    calls = []

    def handle(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        raise httpx.ReadTimeout("private text", request=request)

    client = OpenRouterClient("fake", transport=httpx.MockTransport(handle))
    with pytest.raises(OpenRouterError, match="request failed") as caught:
        call(client, "private text")
    assert "private text" not in str(caught.value)
    assert len(calls) == 1


@pytest.mark.parametrize("mutation", ["wrong_name", "multiple", "malformed", "duplicate"])
def test_tool_protocol_cannot_invoke_a_different_function(mutation: str) -> None:
    body = tool_response(arguments())
    calls = body["choices"][0]["message"]["tool_calls"]
    if mutation == "wrong_name":
        calls[0]["function"]["name"] = "commit"
    elif mutation == "multiple":
        calls.append(calls[0])
    elif mutation == "malformed":
        calls[0]["function"]["arguments"] = "{"
    else:
        calls[0]["function"]["arguments"] = '{"intents":[],"intents":["thanks"]}'
    with pytest.raises(OpenRouterError, match="invalid tool"):
        call(client_for(body))


def test_missing_usage_never_releases_the_budget_reservation() -> None:
    class Budget:
        reserved = False
        settled = False

        def reserve(self, amount: Decimal) -> None:
            self.reserved = True

        def settle(self, cost: Decimal) -> None:
            self.settled = True

    budget = Budget()
    client = OpenRouterClient(
        "fake",
        budget=budget,
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json=tool_response(arguments(), usage={}))
        ),
    )
    with pytest.raises(OpenRouterError, match="missing usage"):
        call(client)
    assert budget.reserved and not budget.settled


def test_process_spend_budget_blocks_after_limit() -> None:
    from bot_core.openrouter import ProcessSpendBudget

    budget = ProcessSpendBudget(Decimal("0.01"))
    client = OpenRouterClient(
        "fake",
        budget=budget,
        input_price_cap=Decimal("100"),
        output_price_cap=Decimal("100"),
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json=tool_response(arguments()))
        ),
    )
    with pytest.raises(OpenRouterError, match="spend limit"):
        call(client)


def test_provider_max_price_uses_configured_margin() -> None:
    seen: list[dict[str, Any]] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content)["provider"]["max_price"])
        return httpx.Response(200, json=tool_response(arguments()))

    client = OpenRouterClient(
        "fake",
        transport=httpx.MockTransport(handle),
        input_price_cap=Decimal("0.99"),
        output_price_cap=Decimal("4.95"),
    )
    call(client)
    assert seen[0]["prompt"] == 0.99
    assert seen[0]["completion"] == 4.95


def _reasoning_400() -> httpx.Response:
    return httpx.Response(400, json={"error": {"message": "Reasoning cannot be disabled"}})


def test_reasoning_rejected_with_400_retries_once_without_field(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Regresja #220: model odrzuca reasoning (HTTP 400) — tura ma się udać bez tego pola."""
    sent: list[dict[str, Any]] = []

    def handle(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        sent.append(payload)
        return (
            _reasoning_400()
            if "reasoning" in payload
            else httpx.Response(200, json=tool_response(arguments()))
        )

    client = OpenRouterClient("synthetic-key", transport=httpx.MockTransport(handle))
    with caplog.at_level("WARNING"):
        result = call(client, "Zgubiłem kartę 0042")
    assert result.arguments["intents"] == ["card_lost_stolen"]
    assert ["reasoning" in p for p in sent] == [True, False]
    assert "Reasoning cannot be disabled" not in caplog.text


def test_other_400_is_not_retried() -> None:
    calls: list[int] = []

    def handle(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(400, json={"error": {"message": "bad schema"}})

    client = OpenRouterClient("synthetic-key", transport=httpx.MockTransport(handle))
    with pytest.raises(OpenRouterError):
        client.complete("x", {"type": "object", "properties": {}}, "p")
    assert len(calls) == 1


def test_reasoning_400_on_retry_still_fails_after_single_retry() -> None:
    calls: list[int] = []

    def handle(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return _reasoning_400()

    client = OpenRouterClient("synthetic-key", transport=httpx.MockTransport(handle))
    with pytest.raises(OpenRouterError, match="HTTP 400"):
        client.complete("x", {"type": "object", "properties": {}}, "p")
    assert len(calls) == 2
