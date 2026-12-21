"""G3: czat tekstowy → HttpKnowledgeClient → Ragger /v1/search (offline, MockTransport).

Pinuje: hity Raggera → Źródła/cytaty, surowy `ragger_response` w final i w podglądzie admina,
oraz brak frazy „Nie dosłyszałem” w kanale text.
"""

from pathlib import Path
from typing import Any

import httpx
import pytest
from bot_core.classifier import Classification
from bot_core.http_knowledge import HttpKnowledgeClient
from fastapi.testclient import TestClient

from .auth_helpers import authed_client
from .auth_helpers import settings as auth_settings
from .test_router_turns import ScriptedClassifier, say, spoken, start

QUESTION = "Ile kosztuje wypłata z bankomatu za granicą?"


def _ragger_body(**changes: Any) -> dict[str, Any]:
    return {
        "trace_id": "ragger-g3",
        "query_class": "retrieve",
        "abstain": False,
        "results": [
            {
                "doc_id": "tariff",
                "title": "Taryfa opłat",
                "text": "Wypłata za granicą kosztuje 3 procent. Minimum 10 złotych.",
                "score": 0.42,
                "source": {"label": "Taryfa opłat, s. 4"},
            }
        ],
        **changes,
    }


def _app_client(tmp_path: Path, body: dict[str, Any], seen: list[httpx.Request]) -> TestClient:
    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=body)

    http = httpx.AsyncClient(
        base_url="https://ragger.invalid", transport=httpx.MockTransport(handle)
    )
    classifier = ScriptedClassifier(
        [("bla bla", Classification(intent="unclear", route="meta", confidence=0.1))]
    )
    return authed_client(
        tmp_path,
        app_settings=auth_settings(tmp_path),
        knowledge_client=HttpKnowledgeClient(http),
        classifier=classifier,
    )


def test_ragger_hits_become_sources_and_raw_json_reaches_final(tmp_path: Path) -> None:
    seen: list[httpx.Request] = []
    client = _app_client(tmp_path, _ragger_body(), seen)
    conversation_id = start(client)

    events = say(client, conversation_id, QUESTION)

    assert len(seen) == 1 and seen[0].url.path == "/v1/search"
    assert spoken(events).startswith(
        ("Na podstawie dokumentu „Taryfa opłat”, ", "Powołując się na dokument „Taryfa opłat”, ")
    )
    final = events[-1][1]
    assert final["route"] == "knowledge"
    assert final["citations"] == [
        {"doc_id": "tariff", "title": "Taryfa opłat", "locator": "Taryfa opłat, s. 4"}
    ]
    assert final["ragger_response"] == _ragger_body()


def test_admin_detail_exposes_raw_ragger_response_on_bot_turn(tmp_path: Path) -> None:
    client = _app_client(tmp_path, _ragger_body(), [])
    conversation_id = start(client)
    say(client, conversation_id, QUESTION)

    detail = client.get(f"/v1/admin/conversations/{conversation_id}")

    assert detail.status_code == 200
    bot = next(t for t in detail.json()["turns"] if t["role"] == "bot" and t.get("citations"))
    assert bot["ragger_response"] == _ragger_body()
    assert bot["citations"][0]["locator"] == "Taryfa opłat, s. 4"


def test_no_evidence_still_exposes_raw_ragger_response_without_sources(tmp_path: Path) -> None:
    body = _ragger_body(abstain=True, results=[])
    client = _app_client(tmp_path, body, [])
    conversation_id = start(client)

    events = say(client, conversation_id, QUESTION)

    assert "Nie mam tej informacji" in spoken(events)
    assert "Źródło:" not in spoken(events)
    final = events[-1][1]
    assert final["citations"] == []
    assert final["ragger_response"] == body


def test_ragger_unavailable_has_no_raw_response_and_no_fake_sources(tmp_path: Path) -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="synthetic-private-body")

    http = httpx.AsyncClient(
        base_url="https://ragger.invalid", transport=httpx.MockTransport(handle)
    )
    client = authed_client(
        tmp_path, app_settings=auth_settings(tmp_path), knowledge_client=HttpKnowledgeClient(http)
    )
    conversation_id = start(client)

    events = say(client, conversation_id, QUESTION)

    final = events[-1][1]
    assert final["citations"] == [] and final["ragger_response"] is None
    assert "synthetic-private-body" not in str(events)


@pytest.mark.parametrize(
    ("failure", "expected_code"),
    [("timeout", "timeout"), (500, "http_5xx"), (401, "http_401"), (403, "http_403")],
)
def test_ragger_failure_is_honest_and_has_specific_debug_code_without_retry(
    tmp_path: Path, failure: str | int, expected_code: str
) -> None:
    requests: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if failure == "timeout":
            raise httpx.ReadTimeout("synthetic-private-timeout", request=request)
        return httpx.Response(int(failure), text="synthetic-private-body")

    http = httpx.AsyncClient(
        base_url="https://ragger.invalid", transport=httpx.MockTransport(handle)
    )
    client = authed_client(
        tmp_path, app_settings=auth_settings(tmp_path), knowledge_client=HttpKnowledgeClient(http)
    )
    conversation_id = start(client)

    events = say(client, conversation_id, QUESTION)

    assert len(requests) == 1
    answer = spoken(events).lower()
    assert "nie mogę teraz tego sprawdzić" in answer
    assert "synthetic-private" not in answer
    debug = client.get(f"/v1/admin/conversations/{conversation_id}/debug").json()
    ragger = debug["turns"][0]["debug"]["ragger"]
    assert ragger["error"] == expected_code
    assert ragger["response"]["status"] == "unavailable"
    assert "synthetic-private" not in str(ragger)


def test_text_channel_unclear_never_says_nie_doslyszalem(tmp_path: Path) -> None:
    client = _app_client(tmp_path, _ragger_body(), [])
    conversation_id = start(client)

    events = say(client, conversation_id, "bla bla")

    assert events[-1][1]["intent"] == "unclear"
    assert "dosłyszałem" not in spoken(events).lower()
    assert "Nie zrozumiałem" in spoken(events)
