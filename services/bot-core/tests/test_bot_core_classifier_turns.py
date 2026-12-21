"""LLM → real turn/SSE integration at the transport boundary (ADR §3/5, D-90)."""

import json
import time
from pathlib import Path
from typing import Any, cast

import httpx
import pytest
from bot_core.answer import KnowledgeAnswerer
from bot_core.knowledge import SearchResult
from bot_core.llm_classifier import LLMClassifier
from bot_core.openrouter import OpenRouterClient
from fastapi import FastAPI

from .auth_helpers import authed_client
from .auth_helpers import settings as auth_settings


class Knowledge:
    def __init__(self) -> None:
        self.queries: list[str] = []

    async def search(
        self, query: str, *, groups: list[str], top_k: int, trace_id: str
    ) -> SearchResult:
        self.queries.append(query)
        return SearchResult(status="no_evidence")


def turn(
    tmp_path: Path,
    intents: list[str],
    confidence: float = 0.95,
    delay: float = 0,
    *,
    product_id: str | None = None,
    **settings: Any,
) -> tuple[list[tuple[str, Any]], Knowledge]:
    def handle(request: httpx.Request) -> httpx.Response:
        time.sleep(delay)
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
                                                "intents": intents,
                                                "confidence": confidence,
                                                "slots": {},
                                                "search_query": "private@example.test",
                                            }
                                        ),
                                    },
                                }
                            ],
                        },
                    }
                ],
                "usage": {"cost": 0.001},
            },
        )

    knowledge = Knowledge()
    llm = LLMClassifier(OpenRouterClient("fake", transport=httpx.MockTransport(handle)))
    config = auth_settings(
        tmp_path,
        filler_after_s=0.01,
        timeout_classify_s=0.1,
        timeout_first_sentence_s=0.2,
        chat_timeout_turn_s=0.2,
        **settings,
    )
    with authed_client(
        tmp_path, app_settings=config, classifier=llm, knowledge_client=knowledge
    ) as client:
        cid = client.post("/v1/conversations", json={"channel": "text"}).json()["conversation_id"]
        cast(FastAPI, client.app).state.store.get(cid).product_id = product_id
        response = client.post(f"/v1/conversations/{cid}/turns", json={"text": "test utterance"})
    events = []
    for block in response.text.strip().split("\n\n"):
        name, data = "", None
        for line in block.splitlines():
            if line.startswith("event:"):
                name = line[6:].strip()
            elif line.startswith("data:"):
                data = json.loads(line[5:])
        events.append((name, data))
    return events, knowledge


@pytest.mark.parametrize("intents", [["balance_check"], ["human_agent"], ["out_of_scope"]])
def test_nonknowledge_routes_never_search(tmp_path: Path, intents: list[str]) -> None:
    events, knowledge = turn(tmp_path, intents)
    assert knowledge.queries == []
    assert events[-1][0] == "final"
    assert events[-1][1]["intent"] == intents[0]


def test_multiple_intents_asks_where_to_start_without_ending_or_searching(tmp_path: Path) -> None:
    events, knowledge = turn(tmp_path, ["thanks", "goodbye"])
    answer = " ".join(d["text"] for n, d in events if n == "sentence")
    assert "Od czego" in answer
    assert events[-1][1]["intents"] == ["thanks", "goodbye"]
    assert events[-1][1]["end_conversation"] is False
    assert knowledge.queries == []


def test_greeting_plus_fee_asks_for_product_without_topic_choice(tmp_path: Path) -> None:
    events, knowledge = turn(tmp_path, ["greeting", "fees_question"])
    answer = " ".join(d["text"] for n, d in events if n == "sentence")
    assert "Od czego" not in answer
    assert events[-1][1]["route"] == "knowledge"
    assert events[-1][1]["intent"] == "fees_question"
    assert events[-1][1]["clarification_needed"] is True
    assert "którego konta lub karty" in answer
    assert knowledge.queries == []


def test_uncertain_knowledge_asks_instead_of_searching(tmp_path: Path) -> None:
    events, knowledge = turn(tmp_path, ["fees_question"], confidence=0.2)
    assert knowledge.queries == []
    assert events[-1][1]["clarification_needed"] is True


def test_slow_classifier_emits_filler_then_final_without_waiting_for_provider(
    tmp_path: Path,
) -> None:
    events, knowledge = turn(tmp_path, ["fees_question"], delay=0.15)
    assert events[0][0] == "filler"
    assert events[-1][0] == "final"
    spoken = " ".join(d["text"] for n, d in events if n == "sentence")
    assert "nie udało mi się teraz znaleźć odpowiedzi" in spoken.lower()
    # H2: kod przyczyny zostaje w ślad techniczny, nie w zdaniu do klienta.
    assert events[-1][1]["knowledge_answer"]["failure_reason"] == "timeout:classify"
    assert knowledge.queries == []


def test_knowledge_uses_safe_standalone_query(tmp_path: Path) -> None:
    events, knowledge = turn(
        tmp_path, ["fees_question"], product_id="rachunek_oszczednosciowy_plus"
    )
    # D-110: bez rewritera zapytanie to zredagowane pytanie klienta + nazwa produktu.
    assert knowledge.queries == ["Rachunek Oszczędnościowy PLUS test utterance"]
    assert events[-1][1]["route"] == "knowledge"


def test_llm_knowledge_question_reaches_default_fixture_and_returns_citation(
    tmp_path: Path,
) -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if body["tool_choice"]["function"]["name"] == "answer_knowledge":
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
                                            "name": "answer_knowledge",
                                            "arguments": json.dumps(
                                                {
                                                    "sentences": [
                                                        (
                                                            "Opłata wynosi 3 procent, "
                                                            "minimum dziesięć złotych."
                                                        )
                                                    ],
                                                    "sources": [0],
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
                                                "intents": ["fees_question"],
                                                "confidence": 0.95,
                                                "slots": {"fee_topic": "atm"},
                                                "search_query": "Wypłaty za granicą",
                                            }
                                        ),
                                    },
                                }
                            ],
                        },
                    }
                ],
                "usage": {"cost": 0.001},
            },
        )

    llm = LLMClassifier(OpenRouterClient("fake", transport=httpx.MockTransport(handle)))
    with authed_client(
        tmp_path,
        classifier=llm,
        answerer=KnowledgeAnswerer(OpenRouterClient("fake", transport=httpx.MockTransport(handle))),
    ) as client:
        cid = client.post("/v1/conversations", json={"channel": "text"}).json()["conversation_id"]
        cast(FastAPI, client.app).state.store.get(cid).product_id = "pko_konto_za_zero"
        response = client.post(
            f"/v1/conversations/{cid}/turns",
            json={"text": "Ile kosztuje wypłata z bankomatu za granicą?"},
        )
    payloads = [
        json.loads(line[5:]) for line in response.text.splitlines() if line.startswith("data:")
    ]
    answer = " ".join(payload["text"] for payload in payloads if "text" in payload)
    assert "3 procent" in answer and answer.count("dokument") >= 1 and "Źródło:" not in answer
    assert payloads[-1]["citations"][0]["doc_id"] == "fake-toip-konto-proste"
