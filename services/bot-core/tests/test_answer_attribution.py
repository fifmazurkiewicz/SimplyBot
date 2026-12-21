"""SB-answer-attribution: odpowiedź z wiedzy zaczyna się od przypisania źródła (czat i Gemini Live).

Offline: Ragger przez MockTransport; tytuł pochodzi z kontraktu, nie z modelu.
"""

from pathlib import Path
from typing import Any

import pytest
from bot_core import gemini_live
from bot_core.classifier import Classification
from bot_core.http_knowledge import HttpKnowledgeClient
from bot_core.knowledge import Hit
from fastapi.testclient import TestClient

from .auth_helpers import authed_client
from .auth_helpers import settings as auth_settings
from .test_bot_core_answer import _answer, _hits
from .test_g3_knowledge_regression import QUESTION, _ragger_body
from .test_router_turns import ScriptedClassifier, say, spoken, start

PREFIXES = ("Na podstawie dokumentu", "Powołując się na dokument")


def _client(tmp_path: Path, body: dict[str, Any], **extra: Any) -> TestClient:
    import httpx

    http = httpx.AsyncClient(
        base_url="https://ragger.invalid",
        transport=httpx.MockTransport(lambda _r: httpx.Response(200, json=body)),
    )
    return authed_client(
        tmp_path,
        app_settings=auth_settings(tmp_path, **extra),
        knowledge_client=HttpKnowledgeClient(http),
        classifier=ScriptedClassifier(
            [("bla bla", Classification(intent="unclear", route="meta", confidence=0.1))]
        ),
    )


def test_chat_answer_starts_with_source_title_without_trailing_source_line(tmp_path: Path) -> None:
    client = _client(tmp_path, _ragger_body())
    text = spoken(say(client, start(client), QUESTION))
    assert text.startswith(tuple(f"{p} „Taryfa opłat”, " for p in PREFIXES))
    assert "Źródło:" not in text


def test_refusal_has_no_attribution(tmp_path: Path) -> None:
    client = _client(tmp_path, _ragger_body(abstain=True, results=[]))
    text = spoken(say(client, start(client), QUESTION))
    assert "Nie mam tej informacji" in text
    assert not text.startswith(PREFIXES)


def test_small_talk_has_no_attribution(tmp_path: Path) -> None:
    client = _client(tmp_path, _ragger_body())
    text = spoken(say(client, start(client), "bla bla"))
    assert not any(p in text for p in PREFIXES)


def test_gemini_live_tool_answer_starts_with_short_spoken_title(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        gemini_live,
        "mint_token",
        lambda *_a, **_k: {"token": "auth_tokens/t", "expires_at": "2030-01-01T00:00:00Z"},
    )
    body = _ragger_body()
    body["results"][0]["title"] = (
        "Tabela 2. Taryfa opłat i prowizji — PKO Konto bez Granic, obowiązuje od stycznia 2026"
    )
    client = _client(tmp_path, body, gemini_api_key="server-side-key")
    session = client.post("/v1/live/sessions")
    assert session.status_code == 201, session.text
    cid = session.json()["conversation_id"]
    result = client.post(f"/v1/live/{cid}/ask", json={"query": QUESTION})
    assert result.status_code == 200, result.text
    answer = result.json()["answer"]
    assert answer.startswith(tuple(f"{p} Taryfa opłat i prowizji, " for p in PREFIXES))
    assert "Źródło" not in answer and "Tabela" not in answer and "„" not in answer


def _linked_body(url: str | None, *, nested: bool = False) -> dict[str, Any]:
    body = _ragger_body()
    if nested:
        body["results"][0]["source"]["url"] = url
    else:
        body["results"][0]["source_url"] = url
    return body


def _final(client: TestClient, query: str = QUESTION) -> dict[str, Any]:
    final: dict[str, Any] = say(client, start(client), query)[-1][1]
    return final


@pytest.mark.parametrize("nested", [False, True])
def test_chat_final_frame_carries_attribution_link_and_citation_url(
    tmp_path: Path, nested: bool
) -> None:
    url = "https://bank.example/taryfa"
    final = _final(_client(tmp_path, _linked_body(url, nested=nested)))
    assert final["citations"][0]["url"] == url
    assert final["knowledge_answer"]["attribution_links"] == [{"title": "Taryfa opłat", "url": url}]


def test_missing_or_unsafe_source_url_gives_title_without_link(tmp_path: Path) -> None:
    for bad in (None, "javascript:alert(1)", "https://bank.example/a b"):
        final = _final(_client(tmp_path, _linked_body(bad)))
        assert "url" not in final["citations"][0]
        assert "attribution_links" not in (final.get("knowledge_answer") or {})


def test_voice_attribution_never_contains_url() -> None:
    from bot_core.answer import attribution_links
    from bot_core.knowledge import Hit

    hit = Hit("d", "Taryfa opłat", "t", "s. 1", 1.0, url="https://bank.example/taryfa")
    assert attribution_links([hit], "voice") == []
    assert attribution_links([hit], "text") == [
        {"title": "Taryfa opłat", "url": "https://bank.example/taryfa"}
    ]


def test_plural_formula_for_two_documents_and_title_with_i_stays_singular() -> None:
    two = _answer(["Odpowiedź."], _hits(2), [0, 1])
    assert two.sentences[0].startswith(
        (
            "Na podstawie dokumentów „Dokument 0” i „Dokument 1”, ",
            "Powołując się na dokumenty „Dokument 0” i „Dokument 1”, ",
        )
    )
    voice = _answer(["Odpowiedź."], _hits(2), [0, 1], channel="voice")
    assert voice.sentences[0].startswith(
        (
            "Na podstawie dokumentów Dokument 0 i Dokument 1, ",
            "Powołując się na dokumenty Dokument 0 i Dokument 1, ",
        )
    )
    one = _answer(["Odpowiedź."], [Hit("t", "Taryfa opłat i prowizji", "T.", "s. 1", 1)], [0])
    assert one.sentences[0].startswith(("Na podstawie dokumentu „", "Powołując się na dokument „"))
