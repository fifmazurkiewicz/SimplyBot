"""RAG-04: offline contract bot ↔ Ragger ``POST /v1/simplybot/search``.

Pins the request/response envelope from vendored
``services/bot-core/contracts/search.openapi.yaml`` (Ragger API-01) and
SimplyBot ADR 0001 §3 / D-62, via ``httpx.MockTransport``. No network,
no golden benchmark, no live Ragger — those stay owner-run outside CI.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import httpx
import yaml  # type: ignore[import-untyped]
from bot_core.knowledge import Hit
from bot_core.ragger_client import HttpRaggerClient
from bot_core.turns import KNOWLEDGE_GROUPS

_OPENAPI_PATH = Path(__file__).resolve().parents[1] / "contracts" / "search.openapi.yaml"


def _ok_body(**changes: Any) -> dict[str, Any]:
    """Full OpenAPI-valid SearchResponse (extras ignored by HttpKnowledgeClient)."""
    body: dict[str, Any] = {
        "trace_id": "ragger-contract-trace",
        "query_class": "retrieve",
        "abstain": False,
        "degraded": [],
        "timings_ms": {"total": 12},
        "results": [
            {
                "rank": 1,
                "chunk_id": "chunk-synth-1",
                "doc_id": "doc-synth-1",
                "title": "Synthetic fee schedule",
                "page": 1,
                "content_hash": "0c97f7c81feb3971387900475bf8462ff00466747f27bbb89d1e89798af6bcc1",
                "text": "Synthetic monthly fee is 5 PLN.",
                "score": 0.42,
                "source": {"label": "Synthetic fee schedule, p. 1"},
                "stages": {
                    "bm25": {"rank": 1, "score": 0.5},
                    "knn": {"rank": None, "score": None},
                    "rrf": {"rank": 1, "score": 0.42},
                },
            }
        ],
    }
    body.update(changes)
    return body


def _load_openapi() -> dict[str, Any]:
    doc = yaml.safe_load(_OPENAPI_PATH.read_text(encoding="utf-8"))
    assert isinstance(doc, dict)
    return doc


def test_rag04_contract_2_removes_legacy_decision_fields() -> None:
    """Guard migracji Ragger `/v1`: bez pól drex, od 3.1.0 `pipeline.decision_threshold`."""
    doc = _load_openapi()
    schemas = doc["components"]["schemas"]

    assert doc["info"]["version"] == "3.2.0"
    document = schemas["Document"]
    assert {"title", "created_at", "updated_at"} <= set(document["required"])
    assert "drex_rejected" not in schemas["SearchResponse"]["properties"]
    assert "drex" not in schemas["Stages"]["properties"]
    assert "drex" not in schemas["SearchTrace"]["properties"]
    assert "drex_skipped" not in schemas["SearchTrace"]["properties"]


def test_rag04_simplybot_search_is_pinned_and_client_never_sends_history() -> None:
    """D-145: kontrakt ma `/v1/simplybot/search` (bez drugiego rewrite w Raggerze), a bot
    wysyła tylko pola żądania SimplyBot — bez `history` i bez starego `/v1/search`."""
    doc = _load_openapi()
    post = doc["paths"]["/v1/simplybot/search"]["post"]
    assert post["operationId"] == "simplybotSearch"
    request_schema = post["requestBody"]["content"]["application/json"]["schema"]

    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=_ok_body())

    assert asyncio.run(_search(handle)).status == "ok"
    assert [r.url.path for r in seen] == ["/v1/simplybot/search"]
    body = json.loads(seen[0].content)
    assert "history" not in body
    _validate(doc, request_schema, body, "SearchRequest")


def _resolve(doc: dict[str, Any], schema: dict[str, Any]) -> dict[str, Any]:
    ref = schema.get("$ref")
    if not isinstance(ref, str) or not ref.startswith("#/"):
        return schema
    node: Any = doc
    for part in ref[2:].split("/"):
        assert isinstance(node, dict) and part in node, f"unresolved $ref {ref}"
        node = node[part]
    assert isinstance(node, dict)
    return node


def _type_ok(value: Any, expected: str | list[Any]) -> bool:
    kinds = expected if isinstance(expected, list) else [expected]
    checkers: dict[str, Any] = {
        "object": lambda v: isinstance(v, dict),
        "array": lambda v: isinstance(v, list),
        "string": lambda v: isinstance(v, str),
        "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
        "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
        "boolean": lambda v: isinstance(v, bool),
        "null": lambda v: v is None,
    }
    return any(checkers[kind](value) for kind in kinds if kind in checkers)


def _validate(doc: dict[str, Any], schema: dict[str, Any], value: Any, path: str) -> None:
    schema = _resolve(doc, schema)

    if "oneOf" in schema:
        errors: list[str] = []
        for i, option in enumerate(schema["oneOf"]):
            try:
                _validate(doc, option, value, f"{path}.oneOf[{i}]")
                return
            except AssertionError as exc:
                errors.append(str(exc))
        raise AssertionError(f"{path}: no oneOf matched ({'; '.join(errors)})")

    if "type" in schema:
        assert _type_ok(value, schema["type"]), f"{path}: type {schema['type']}, got {value!r}"

    if "enum" in schema:
        assert value in schema["enum"], f"{path}: {value!r} not in enum {schema['enum']}"

    if "const" in schema:
        assert value == schema["const"], f"{path}: expected const {schema['const']!r}"

    if isinstance(value, str):
        if "minLength" in schema:
            assert len(value) >= schema["minLength"], f"{path}: minLength"
        if "maxLength" in schema:
            assert len(value) <= schema["maxLength"], f"{path}: maxLength"

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema:
            assert value >= schema["minimum"], f"{path}: minimum"
        if "maximum" in schema:
            assert value <= schema["maximum"], f"{path}: maximum"

    if isinstance(value, list) and "items" in schema:
        if "maxItems" in schema:
            assert len(value) <= schema["maxItems"], f"{path}: maxItems"
        if "minItems" in schema:
            assert len(value) >= schema["minItems"], f"{path}: minItems"
        for i, item in enumerate(value):
            _validate(doc, schema["items"], item, f"{path}[{i}]")

    if isinstance(value, dict):
        required = schema.get("required", [])
        for key in required:
            assert key in value, f"{path}: missing required {key!r}"
        props = schema.get("properties", {})
        for key, child in value.items():
            if key in props:
                _validate(doc, props[key], child, f"{path}.{key}")
            elif schema.get("additionalProperties") is False:
                raise AssertionError(f"{path}: unexpected property {key!r}")
            elif isinstance(schema.get("additionalProperties"), dict):
                _validate(
                    doc,
                    schema["additionalProperties"],
                    child,
                    f"{path}.{key}",
                )


async def _search(handler: Any, **kwargs: Any) -> Any:
    async with httpx.AsyncClient(
        base_url="https://ragger.contract.invalid",
        transport=httpx.MockTransport(handler),
        follow_redirects=False,
    ) as http:
        return await HttpRaggerClient(http, timeout_s=0.5).search(
            kwargs.pop("query", "jaka jest oplata miesieczna"),
            groups=kwargs.pop("groups", list(KNOWLEDGE_GROUPS)),
            top_k=kwargs.pop("top_k", 3),
            trace_id="bot-contract-trace",
        )


def test_rag04_offline_search_envelope_uses_simplybot_group() -> None:
    """CI stub: request shape + simplybot scope + Hit mapping (no network)."""
    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=_ok_body())

    result = asyncio.run(_search(handle))

    assert len(seen) == 1
    request = seen[0]
    assert request.method == "POST"
    assert request.url.path == "/v1/simplybot/search"
    assert request.headers["accept"] == "application/json"

    payload = json.loads(request.content)
    assert set(payload) == {"query", "scope", "top_k", "pipeline"}
    assert payload["pipeline"] == {"decision_threshold": 0.55}
    assert payload["scope"] == {"group_ids": ["simplybot"]}
    assert payload["top_k"] == 3
    assert isinstance(payload["query"], str) and payload["query"].strip()

    assert result.status == "ok"
    assert result.ragger_trace_id == "ragger-contract-trace"
    assert result.hits == [
        Hit(
            "doc-synth-1",
            "Synthetic fee schedule",
            "Synthetic monthly fee is 5 PLN.",
            "Synthetic fee schedule, p. 1",
            0.42,
            chunk_id="chunk-synth-1",
            page=1,
            content_hash="0c97f7c81feb3971387900475bf8462ff00466747f27bbb89d1e89798af6bcc1",
        )
    ]


def test_rag04_offline_abstain_is_no_evidence() -> None:
    result = asyncio.run(
        _search(lambda _r: httpx.Response(200, json=_ok_body(abstain=True, results=[])))
    )
    assert result.status == "no_evidence"
    assert result.hits == []


def test_rag04_openapi_schema_validation() -> None:
    """Vendored OpenAPI: client request + Ragger-shaped response validate in CI."""
    doc = _load_openapi()
    assert str(doc.get("openapi", "")).startswith("3.")
    post = doc["paths"]["/v1/simplybot/search"]["post"]
    request_schema = post["requestBody"]["content"]["application/json"]["schema"]
    response_schema = post["responses"]["200"]["content"]["application/json"]["schema"]

    seen: list[dict[str, Any]] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return httpx.Response(200, json=_ok_body())

    result = asyncio.run(_search(handle))
    assert result.status == "ok"
    assert len(seen) == 1

    _validate(doc, request_schema, seen[0], "SearchRequest")
    _validate(doc, response_schema, _ok_body(), "SearchResponse")
    _validate(
        doc,
        response_schema,
        _ok_body(abstain=True, results=[]),
        "SearchResponse.abstain",
    )
