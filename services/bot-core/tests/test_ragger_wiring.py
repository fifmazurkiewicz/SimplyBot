"""Faza D: create_app z knowledge_client=http woła Raggera z Bearer+X-API-Key."""

import asyncio
import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from bot_core.config import Settings
from bot_core.knowledge import FakeKnowledgeClient
from bot_core.main import create_app
from bot_core.ragger_client import HttpRaggerClient

KEY = "QA24synth-" + "a" * 12  # niska entropia: nie jest sekretem dla skanera


def _body() -> dict[str, Any]:
    return {
        "trace_id": "rt-1",
        "query_class": "retrieve",
        "abstain": False,
        "results": [
            {
                "doc_id": "tariff",
                "title": "Synthetic tariff",
                "text": "Opłata 5 PLN.",
                "score": 0.5,
                "source": {"label": "Taryfa, s. 4"},
            }
        ],
    }


def _settings(tmp_path: Path, **kw: Any) -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        classifier_backend="stub",
        accounts_db_path=str(tmp_path / "a.sqlite"),
        **kw,
    )


def test_explicit_fake_uses_fake_client(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path, knowledge_client="fake"))
    assert isinstance(app.state.turn_deps.knowledge, FakeKnowledgeClient)


def test_default_knowledge_client_is_http(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    real = httpx.AsyncClient

    def mocked(**kw: Any) -> httpx.AsyncClient:
        return real(
            transport=httpx.MockTransport(lambda r: httpx.Response(200, json=_body())),
            **{k: v for k, v in kw.items() if k != "transport"},
        )

    monkeypatch.setattr("bot_core.main.httpx.AsyncClient", mocked)
    app = create_app(
        _settings(tmp_path, ragger_base_url="https://ragger.invalid", ragger_api_key=KEY)
    )
    assert isinstance(app.state.turn_deps.knowledge, HttpRaggerClient)
    assert app.state.group_documents is app.state.turn_deps.knowledge
    assert Settings(_env_file=None).knowledge_client == "http"


def test_http_config_wires_real_client_with_bearer_and_redacted_query(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=_body())

    real = httpx.AsyncClient

    def mocked(**kw: Any) -> httpx.AsyncClient:
        return real(transport=httpx.MockTransport(handle), **kw)

    monkeypatch.setattr("bot_core.main.httpx.AsyncClient", mocked)
    app = create_app(
        _settings(
            tmp_path,
            knowledge_client="http",
            ragger_base_url="https://ragger.invalid",
            ragger_api_key=KEY,
        )
    )
    knowledge = app.state.turn_deps.knowledge
    assert isinstance(knowledge, HttpRaggerClient)

    result = asyncio.run(
        knowledge.search(
            "opłata, karta 4111111111111111", groups=["simplybot"], top_k=3, trace_id="t"
        )
    )

    assert result.status == "ok"
    assert [h.locator for h in result.hits] == ["Taryfa, s. 4"]
    assert result.ragger_trace_id == "rt-1"
    (request,) = seen
    assert str(request.url) == "https://ragger.invalid/v1/simplybot/search"
    assert request.headers["authorization"] == f"Bearer {KEY}"
    assert request.headers["x-api-key"] == KEY
    body = json.loads(request.content)
    assert body["scope"] == {"group_ids": ["simplybot"]}
    assert "4111111111111111" not in body["query"]


def test_unauthorized_ragger_is_unavailable_not_fake(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    real = httpx.AsyncClient
    monkeypatch.setattr(
        "bot_core.main.httpx.AsyncClient",
        lambda **kw: real(
            transport=httpx.MockTransport(lambda r: httpx.Response(401, text="QA24synth-body")),
            **kw,
        ),
    )
    app = create_app(
        _settings(
            tmp_path,
            knowledge_client="http",
            ragger_base_url="https://ragger.invalid",
            ragger_api_key=KEY,
        )
    )
    result = asyncio.run(
        app.state.turn_deps.knowledge.search("opłata", groups=["simplybot"], top_k=3, trace_id="t")
    )
    assert result.status == "unavailable" and result.hits == []
    assert KEY not in caplog.text and "QA24synth-body" not in caplog.text
