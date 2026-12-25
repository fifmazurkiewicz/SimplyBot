"""Pre-D contract: Ragger docs/api/search.openapi.yaml and SimplyBot ADR §3."""

import asyncio
import json
import logging
from typing import Any

import httpx
import pytest
from bot_core.knowledge import Hit
from bot_core.ragger_client import HttpRaggerClient


def payload(**changes: Any) -> dict[str, Any]:
    return {
        "trace_id": "ragger-trace",
        "query_class": "retrieve",
        "abstain": False,
        "degraded": [],
        "timings_ms": {"total": 12},
        "results": [
            {
                "doc_id": "tariff",
                "title": "Synthetic tariff",
                "page": 4,
                "text": "Synthetic fee is 5 PLN.",
                "score": 0.03,
                "rank": 1,
                "source": {"label": "Synthetic tariff, p. 4", "url": None},
                "stages": {},
            }
        ],
        **changes,
    }


def search(handler: Any, **kwargs: Any) -> Any:
    async def run() -> Any:
        async with httpx.AsyncClient(
            base_url="https://ragger.invalid",
            transport=httpx.MockTransport(handler),
            follow_redirects=True,
        ) as http:
            return await HttpRaggerClient(http, timeout_s=0.25).search(
                kwargs.pop("query", "fee"),
                groups=kwargs.pop("groups", ["simplybot"]),
                top_k=kwargs.pop("top_k", 3),
                trace_id="bot-trace",
            )

    return asyncio.run(run())


def test_maps_citation_and_trace_and_redacts_outbound_query() -> None:
    requests: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=payload())

    result = search(handle, query="fee synthetic@example.invalid 4111111111111111")
    assert result.status == "ok"
    assert result.hits == [
        Hit(
            "tariff",
            "Synthetic tariff",
            "Synthetic fee is 5 PLN.",
            "Synthetic tariff, p. 4",
            0.03,
            page=4,
        )
    ]
    assert result.ragger_trace_id == "ragger-trace"
    assert result.raw_response is not None
    assert result.raw_response["trace_id"] == "ragger-trace"
    assert result.raw_response["results"][0]["doc_id"] == "tariff"
    assert len(requests) == 1
    request = requests[0]
    assert request.method == "POST" and request.url.path == "/v1/simplybot/search"
    assert request.headers["accept"] == "application/json"
    body = json.loads(request.content)
    assert body["scope"] == {"group_ids": ["simplybot"]}
    assert body["top_k"] == 3
    assert "synthetic@example.invalid" not in body["query"]
    assert "4111111111111111" not in body["query"]
    assert set(body) == {"query", "scope", "top_k", "pipeline"}
    assert body["pipeline"] == {"decision_threshold": 0.55}
    assert request.extensions["timeout"]["read"] == 0.25


@pytest.mark.parametrize(
    "changes",
    [
        {"abstain": True},
        {"results": []},
        {"query_class": "clarify"},
        {"query_class": "refuse"},
    ],
)
def test_no_evidence_means_no_hits(changes: dict[str, Any]) -> None:
    result = search(lambda request: httpx.Response(200, json=payload(**changes)))
    assert result.status == "no_evidence"
    assert result.hits == []


@pytest.mark.parametrize("status", [301, 401, 403, 429, 503])
def test_errors_never_retry_or_fall_back_to_fake(
    status: int, caplog: pytest.LogCaptureFixture
) -> None:
    calls: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(
            status, text="synthetic-private-body", headers={"location": "https://other.invalid/"}
        )

    with caplog.at_level(logging.DEBUG):
        result = search(handle)
    assert calls == ["https://ragger.invalid/v1/simplybot/search"]
    assert result.status == "unavailable" and result.hits == []
    assert "synthetic-private-body" not in caplog.text


@pytest.mark.parametrize(
    "body",
    [
        None,
        {"results": []},
        payload(abstain="false"),
        payload(results=[{"doc_id": "incomplete"}]),
        payload(results=[{**payload()["results"][0], "score": "NaN"}]),
    ],
)
def test_invalid_response_is_unavailable(body: Any) -> None:
    result = search(lambda request: httpx.Response(200, json=body))
    assert result.status == "unavailable" and result.hits == []


def test_timeout_is_unavailable_without_retry() -> None:
    calls = []

    def handle(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        raise httpx.ReadTimeout("synthetic-private-error", request=request)

    result = search(handle)
    assert len(calls) == 1
    assert result.status == "unavailable" and result.hits == []


@pytest.mark.parametrize("kwargs", [{"groups": []}, {"top_k": 0}, {"top_k": 31}, {"query": " "}])
def test_invalid_input_never_broadens_scope_or_sends_request(kwargs: dict[str, Any]) -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        pytest.fail("Invalid input must not reach Ragger")

    result = search(handle, **kwargs)
    assert result.status == "unavailable"
    assert result.error == "invalid_request"


def test_blik_fee_request_uses_valid_bounds_and_reaches_http() -> None:
    requests: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=payload())

    result = search(
        handle,
        query="Opłata za przelew na telefon BLIK PKO Konto za Zero",
        groups=["simplybot"],
        top_k=10,
    )

    assert result.status == "ok" and len(requests) == 1
    assert json.loads(requests[0].content)["top_k"] == 10


def test_ragger_order_and_requested_limit_are_preserved() -> None:
    rows = payload()["results"]
    second = {**rows[0], "doc_id": "second", "score": 0.99}
    result = search(
        lambda request: httpx.Response(200, json=payload(results=[*rows, second])), top_k=1
    )
    assert result.status == "ok"
    assert [hit.doc_id for hit in result.hits] == ["tariff"]


def test_invalid_json_is_unavailable() -> None:
    result = search(lambda request: httpx.Response(200, content=b"not json"))
    assert result.status == "unavailable" and result.hits == []


@pytest.mark.parametrize(
    ("query", "secret"),
    [
        ("Zapomniałem hasła, moje hasło to QA24synthPass42!", "QA24synthPass42!"),
        ("Jak zmienić hasło w aplikacji?", None),
    ],
)
def test_explicit_password_disclosure_is_removed_without_changing_reset_questions(
    query: str, secret: str | None
) -> None:
    """ADR §3/AGENTS: explicit secrets stay off wire; legitimate knowledge queries work."""
    outgoing: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        outgoing.append(json.loads(request.content)["query"])
        return httpx.Response(200, json=payload())

    result = search(handle, query=query)

    assert result.status == "ok"
    assert len(outgoing) == 1
    if secret is None:
        assert outgoing[0] == query
    else:
        assert secret not in outgoing[0]
        assert "Zapomniałem" in outgoing[0]
