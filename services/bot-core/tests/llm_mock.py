"""Atrapa HTTP dla odpowiedzi LLM (D-143): odpowiadający prosi o `response_format`, nie o tool.

`structured(handler)` pozwala starym atrapom pisać tool_calls: żądanie dostaje dodatkowo
`tool_choice` z nazwy schematu, a odpowiedź z tool_calls wraca jako `message.content`.
"""

import json
from collections.abc import Callable
from typing import Any

import httpx


def system_text(body: dict[str, Any]) -> str:
    """Prompt systemowy z żądania: napis albo (D-149) części z breakpointem cache."""
    content = body["messages"][0]["content"]
    return content if isinstance(content, str) else "".join(part["text"] for part in content)


def structured(handler: Callable[[httpx.Request], httpx.Response]) -> httpx.MockTransport:
    def wrapped(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if "response_format" not in body:
            return handler(request)
        name = body["response_format"]["json_schema"]["name"]
        body["tool_choice"] = {"type": "function", "function": {"name": name}}
        legacy = httpx.Request(
            request.method, request.url, headers=request.headers, content=json.dumps(body)
        )
        response = handler(legacy)
        data = json.loads(response.content)
        for choice in data.get("choices") or []:
            calls = (choice.get("message") or {}).get("tool_calls")
            if calls:
                choice["message"] = {"content": calls[0]["function"]["arguments"]}
                choice["finish_reason"] = "stop"
        return httpx.Response(response.status_code, json=data)

    return httpx.MockTransport(wrapped)
