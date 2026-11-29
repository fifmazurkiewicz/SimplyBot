"""One OpenRouter request, no retries, no provider bodies in errors or logs."""

import json
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Protocol

import httpx

MODEL = "google/gemini-3.8-flash"
MAX_TOKENS = 1024
# USD / million tokens. Provider caps also bound the evaluation reservation.
INPUT_PRICE = Decimal("0.825")
OUTPUT_PRICE = Decimal("4.125")


class OpenRouterError(RuntimeError):
    """Sanitized failure safe to display; never includes provider/input text."""


class Budget(Protocol):
    def reserve(self, amount: Decimal) -> None: ...
    def settle(self, cost: Decimal) -> None: ...


@dataclass(frozen=True)
class Completion:
    arguments: dict[str, Any]
    cost_usd: Decimal | None


class OpenRouterClient:
    def __init__(
        self,
        api_key: str,
        *,
        timeout: float = 2.0,
        transport: httpx.BaseTransport | None = None,
        budget: Budget | None = None,
    ) -> None:
        self._api_key = api_key
        self.timeout = timeout
        self.transport = transport
        self.budget = budget

    def complete(
        self,
        text: str,
        schema: dict[str, Any],
        prompt: str,
        *,
        tool_name: str = "classify_intents",
    ) -> Completion:
        if not self._api_key:
            raise OpenRouterError("missing API key")
        body = {
            "model": MODEL,
            "messages": [
                {"role": "system", "content": prompt},
                {"role": "user", "content": text},
            ],
            "tools": [
                {
                    "type": "function",
                    "function": {
                        "name": tool_name,
                        "description": "Return the structured result",
                        "strict": True,
                        "parameters": schema,
                    },
                }
            ],
            "tool_choice": {"type": "function", "function": {"name": tool_name}},
            "temperature": 0,
            "max_tokens": MAX_TOKENS,
            "reasoning": {"effort": "low"},
            "provider": {
                "require_parameters": True,
                "allow_fallbacks": False,
                "max_price": {
                    "prompt": float(INPUT_PRICE),
                    "completion": float(OUTPUT_PRICE),
                    "request": 0,
                },
            },
        }
        if self.budget is not None:
            # UTF-8 bytes upper-bound ordinary text tokens; 1024 extra tokens cover
            # provider chat/tool framing. No image/audio/server tools in this request.
            token_bound = len(json.dumps(body, ensure_ascii=False).encode()) + 1024
            reserve = (token_bound * INPUT_PRICE + MAX_TOKENS * OUTPUT_PRICE) / 1_000_000
            self.budget.reserve(reserve)
        try:
            with httpx.Client(
                timeout=self.timeout,
                transport=self.transport,
                follow_redirects=False,
                trust_env=False,
            ) as client:
                response = client.post(
                    "https://openrouter.ai/api/v1/chat/completions",
                    json=body,
                    headers={"Authorization": f"Bearer {self._api_key}"},
                )
                response.raise_for_status()
                data = response.json()
        except httpx.HTTPStatusError as error:
            # Only fixed technical tags from an allowlist, never provider message/body.
            hints: list[str] = []
            try:
                message = str(error.response.json().get("error", {}).get("message", "")).lower()
                hints = [
                    tag
                    for tag in (
                        "reasoning",
                        "effort",
                        "max_tokens",
                        "strict",
                        "schema",
                        "tools",
                        "credit",
                        "model",
                        "parameters",
                        "endpoints",
                    )
                    if tag in message
                ]
            except (ValueError, AttributeError, TypeError):
                pass
            raise OpenRouterError(
                f"OpenRouter HTTP {error.response.status_code}; tags={','.join(hints)}"
            ) from None
        except (httpx.HTTPError, ValueError):
            raise OpenRouterError("OpenRouter request failed") from None
        cost = usage_cost(data)
        if self.budget is not None:
            if cost is None:
                raise OpenRouterError("missing usage cost; evaluation stopped")
            self.budget.settle(cost)
        try:
            choice = data["choices"][0]
            if choice["finish_reason"] not in ("tool_calls", "stop"):
                raise ValueError
            calls = choice["message"]["tool_calls"]
            if len(calls) != 1 or calls[0]["type"] != "function":
                raise ValueError
            function = calls[0]["function"]
            if function["name"] != tool_name:
                raise ValueError
            arguments = json.loads(function["arguments"], object_pairs_hook=unique_object)
            if not isinstance(arguments, dict):
                raise ValueError
        except (KeyError, IndexError, TypeError, ValueError):
            raise OpenRouterError("invalid tool response") from None
        return Completion(arguments, cost)


def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def usage_cost(data: Any) -> Decimal | None:
    try:
        raw = data["usage"]["cost"]
        if isinstance(raw, bool) or not isinstance(raw, (int, float, str)):
            return None
        cost = Decimal(str(raw))
        return cost if cost.is_finite() and cost >= 0 else None
    except (KeyError, TypeError, InvalidOperation):
        return None
