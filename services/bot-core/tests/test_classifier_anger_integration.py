"""CORE-09 anger signal joins the real classifier contract (docs/intents.md)."""

import json
from typing import Any

import httpx
import pytest
from bot_core.llm_classifier import LLMClassifier
from bot_core.openrouter import OpenRouterClient


@pytest.mark.parametrize(
    ("intent", "text", "confidence", "expected_intent", "route"),
    [
        ("caller_anger", "Jestem wściekły, to skandal", 0.95, "caller_anger", "escalation"),
        ("caller_anger", "Jestem wściekły", 0.5, "unclear", "meta"),
        ("balance_check", "Jestem zdenerwowany, proszę o saldo", 0.95, "balance_check", "action"),
        ("human_agent", "Jestem wściekły, chcę konsultanta", 0.95, "human_agent", "escalation"),
    ],
)
def test_anger_catalog_supports_local_routes_and_confidence(
    intent: str, text: str, confidence: float, expected_intent: str, route: str
) -> None:
    requests: list[dict[str, Any]] = []

    def handle(request: httpx.Request) -> httpx.Response:
        requests.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "tool_calls",
                        "message": {
                            "tool_calls": [
                                {
                                    "type": "function",
                                    "function": {
                                        "name": "classify_intents",
                                        "arguments": json.dumps(
                                            {
                                                "intents": [intent],
                                                "confidence": confidence,
                                                "slots": {},
                                                "search_query": None,
                                            }
                                        ),
                                    },
                                }
                            ]
                        },
                    }
                ],
                "usage": {"cost": 0.001},
            },
        )

    classifier = LLMClassifier(
        OpenRouterClient("synthetic-key", transport=httpx.MockTransport(handle))
    )
    result = classifier.classify(text)

    assert result.intent == expected_intent
    assert result.route == route
    assert result.clarification_needed is (confidence < 0.75)
    assert result.search_query is None
    assert result.slots == {}
    assert len(requests) == 1
    schema = requests[0]["tools"][0]["function"]["parameters"]
    assert "caller_anger" in schema["properties"]["intents"]["items"]["enum"]
