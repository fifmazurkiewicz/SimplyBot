"""Kontrakt tury (ADR 0001 §2, §3, §5): zachowanie widoczne dla UI i voice gateway."""

import asyncio
import json
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

from bot_core.classifier import StubClassifier
from bot_core.config import Settings
from bot_core.conversations import ConversationStore
from bot_core.escalation import EscalationStore
from bot_core.knowledge import FakeKnowledgeClient, SearchResult
from bot_core.turns import TurnDeps, run_turn
from fastapi.testclient import TestClient

from .auth_helpers import authed_client

FAST = {
    "filler_after_s": 0.05,
    "timeout_knowledge_s": 0.2,
    "timeout_first_sentence_s": 1.0,
    "chat_timeout_knowledge_s": 0.2,
    "chat_timeout_turn_s": 1.0,
}


def settings(**overrides: Any) -> Settings:
    # _env_file=None: lokalny .env programisty nie wpływa na testy.
    return Settings(
        _env_file=None,
        environment="test",
        knowledge_client="fake",
        classifier_backend="stub",
        **{**FAST, **overrides},
    )


def parse_sse(body: str) -> list[tuple[str, Any]]:
    events = []
    for block in body.strip().split("\n\n"):
        name, data = "message", None
        for line in block.splitlines():
            if line.startswith("event:"):
                name = line.removeprefix("event:").strip()
            elif line.startswith("data:"):
                data = json.loads(line.removeprefix("data:").strip())
        events.append((name, data))
    return events


def start(client: TestClient) -> str:
    response = client.post("/v1/conversations", json={"channel": "text"})
    assert response.status_code == 201
    conversation_id: str = response.json()["conversation_id"]
    return conversation_id


def say(client: TestClient, conversation_id: str, text: str) -> list[tuple[str, Any]]:
    response = client.post(f"/v1/conversations/{conversation_id}/turns", json={"text": text})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    return parse_sse(response.text)


def client_app(tmp_path: Path, **create_kwargs: Any) -> TestClient:
    return authed_client(tmp_path, **create_kwargs)


def spoken(events: list[tuple[str, Any]]) -> str:
    return " ".join(data["text"] for name, data in events if name == "sentence")


class SlowKnowledge:
    async def search(
        self, query: str, *, groups: list[str], top_k: int, trace_id: str
    ) -> SearchResult:
        await asyncio.sleep(5)
        raise AssertionError("timeout should have cancelled the search")


class SlowOverBudgetKnowledge:
    """Wolny Ragger: dłużej niż miękki budżet, krócej niż twardy timeout; zwraca trafienie."""

    async def search(
        self, query: str, *, groups: list[str], top_k: int, trace_id: str
    ) -> SearchResult:
        await asyncio.sleep(0.4)
        return await FakeKnowledgeClient().search(
            query, groups=groups, top_k=top_k, trace_id=trace_id
        )


class BrokenKnowledge:
    async def search(
        self, query: str, *, groups: list[str], top_k: int, trace_id: str
    ) -> SearchResult:
        raise ConnectionError("knowledge service down")


class RecordingKnowledge:
    def __init__(self) -> None:
        self.queries: list[str] = []

    async def search(
        self, query: str, *, groups: list[str], top_k: int, trace_id: str
    ) -> SearchResult:
        self.queries.append(query)
        return SearchResult(status="no_evidence", hits=[])


def test_new_conversation_greets_and_asks_how_to_help(tmp_path: Path) -> None:
    client = client_app(tmp_path)

    response = client.post("/v1/conversations", json={"channel": "text"})

    assert response.status_code == 201
    body = response.json()
    assert body["conversation_id"]
    assert "W czym mogę pomóc?" in body["greeting"]


def test_knowledge_question_is_answered_from_document_with_citation(tmp_path: Path) -> None:
    client = client_app(tmp_path)
    conversation_id = start(client)

    events = say(client, conversation_id, "Ile kosztuje wypłata z bankomatu za granicą?")

    answer = spoken(events)
    assert "3 procent" in answer
    assert "Źródło:" not in answer
    assert not any(mark in answer for mark in ("**", "#", "[", "]("))
    name, final = events[-1]
    assert name == "final"
    assert final["route"] == "knowledge"
    assert final["end_conversation"] is False
    assert [c["title"] for c in final["citations"]] == [
        "Taryfa opłat i prowizji — Konto Proste (fikcyjna)"
    ]


def test_question_without_evidence_says_so_instead_of_guessing(tmp_path: Path) -> None:
    client = client_app(tmp_path)
    conversation_id = start(client)

    events = say(client, conversation_id, "Jaki będzie jutro kurs bitcoina?")

    answer = spoken(events).lower()
    assert "nie mam tej informacji" in answer
    assert "konsultant" in answer
    assert events[-1][0] == "final"
    assert events[-1][1]["citations"] == []


def test_slow_knowledge_gets_filler_then_apology_and_turn_still_completes(tmp_path: Path) -> None:
    client = client_app(tmp_path, knowledge_client=SlowKnowledge())
    conversation_id = start(client)

    started = time.monotonic()
    events = say(client, conversation_id, "Ile kosztuje przelew natychmiastowy?")
    elapsed = time.monotonic() - started

    names = [name for name, _ in events]
    assert names[0] == "filler"
    assert "nie udało mi się teraz znaleźć odpowiedzi" in spoken(events).lower()
    assert names[-1] == "final"
    assert events[-1][1]["citations"] == []
    assert elapsed < 2


def test_goodbye_ends_conversation_without_searching_knowledge(tmp_path: Path) -> None:
    knowledge = RecordingKnowledge()
    client = client_app(tmp_path, knowledge_client=knowledge)
    conversation_id = start(client)

    events = say(client, conversation_id, "Dziękuję, do widzenia")

    final = events[-1][1]
    assert final["route"] == "meta"
    assert final["end_conversation"] is True
    assert knowledge.queries == []


def test_greeting_with_a_question_is_not_treated_as_small_talk(tmp_path: Path) -> None:
    client = client_app(tmp_path)
    conversation_id = start(client)

    events = say(
        client, conversation_id, "Dzień dobry, ile kosztuje wypłata z bankomatu za granicą?"
    )

    assert events[-1][1]["route"] == "knowledge"
    assert "3 procent" in spoken(events)


def test_turn_for_unknown_conversation_is_not_found(tmp_path: Path) -> None:
    client = client_app(tmp_path)

    response = client.post("/v1/conversations/nie-ma-takiej/turns", json={"text": "Halo?"})

    assert response.status_code == 404


def test_empty_or_oversized_utterance_is_rejected(tmp_path: Path) -> None:
    client = client_app(tmp_path)
    conversation_id = start(client)

    for text in ("", "   ", "a" * 2001):
        with_text = client.post(f"/v1/conversations/{conversation_id}/turns", json={"text": text})
        assert with_text.status_code == 422, text[:10]


def test_failing_knowledge_service_apologises_instead_of_erroring(tmp_path: Path) -> None:
    client = client_app(tmp_path, knowledge_client=BrokenKnowledge())
    conversation_id = start(client)

    events = say(client, conversation_id, "Ile kosztuje wypłata z bankomatu za granicą?")

    assert "nie mogę teraz tego sprawdzić" in spoken(events).lower()
    assert events[-1][0] == "final"


def test_fast_answer_has_no_filler_and_searches_knowledge_once(tmp_path: Path) -> None:
    knowledge = RecordingKnowledge()
    client = client_app(tmp_path, knowledge_client=knowledge)
    conversation_id = start(client)

    events = say(client, conversation_id, "Ile kosztuje przelew natychmiastowy?")

    assert "filler" not in [name for name, _ in events]
    assert knowledge.queries == ["Ile kosztuje przelew natychmiastowy?"]


def test_turn_stream_follows_the_contract_for_ui_and_voice_gateway(tmp_path: Path) -> None:
    client = client_app(tmp_path, knowledge_client=SlowKnowledge())
    conversation_id = start(client)

    response = client.post(
        f"/v1/conversations/{conversation_id}/turns", json={"text": "Ile kosztuje karta?"}
    )

    events = parse_sse(response.text)
    names = [name for name, _ in events]
    assert set(names) <= {"sentence", "filler", "final"}
    assert names.count("final") == 1 and names[-1] == "final"
    assert names.count("filler") <= 1
    for name, data in events[:-1]:
        assert set(data) == {"text"} and data["text"].strip(), name
    final_keys = set(events[-1][1])
    assert final_keys >= {
        "intent",
        "route",
        "citations",
        "end_conversation",
        "escalation_reason",
        "intents",
        "confidence",
        "clarification_needed",
        "ragger_response",
        "knowledge_answer",
    }
    assert "latency_ms" in final_keys
    assert isinstance(events[-1][1]["latency_ms"], dict)


def test_citation_entries_have_document_id_title_and_locator(tmp_path: Path) -> None:
    client = client_app(tmp_path)
    conversation_id = start(client)

    final = say(client, conversation_id, "Ile kosztuje wypłata z bankomatu za granicą?")[-1][1]

    assert final["citations"] and all(
        set(c) == {"doc_id", "title", "locator"} for c in final["citations"]
    )


def test_conversation_needs_a_valid_channel_and_ends_after_goodbye(tmp_path: Path) -> None:
    client = client_app(tmp_path)

    assert client.post("/v1/conversations", json={"channel": "fax"}).status_code == 422
    assert client.post("/v1/conversations", json={}).status_code == 422

    conversation_id = start(client)
    say(client, conversation_id, "Do widzenia")
    after = client.post(f"/v1/conversations/{conversation_id}/turns", json={"text": "Halo?"})
    assert after.status_code == 409


def test_utterance_length_limit_is_inclusive_and_confidence_is_bounded(tmp_path: Path) -> None:
    client = client_app(tmp_path)
    conversation_id = start(client)
    url = f"/v1/conversations/{conversation_id}/turns"

    assert client.post(url, json={"text": "a" * 2000}).status_code == 200
    assert client.post(url, json={"text": "Halo", "asr_confidence": 1.5}).status_code == 422


class BrokenClassifier:
    def classify(self, text: str) -> Any:
        raise ValueError("classifier bug")


class TrackedSlowKnowledge:
    def __init__(self) -> None:
        self.cancelled = asyncio.Event()

    async def search(
        self, query: str, *, groups: list[str], top_k: int, trace_id: str
    ) -> SearchResult:
        try:
            await asyncio.sleep(5)
        except asyncio.CancelledError:
            self.cancelled.set()
            raise
        return SearchResult(status="no_evidence")


def test_unexpected_turn_error_still_ends_with_apology_and_final(tmp_path: Path) -> None:
    client = client_app(tmp_path)
    app: Any = client.app
    app.state.turn_deps = replace(app.state.turn_deps, classifier=BrokenClassifier())
    conversation_id = start(client)

    events = say(client, conversation_id, "Ile kosztuje karta?")

    spoken_text = spoken(events).lower()
    assert "nie mogę teraz wykonać tego polecenia" in spoken_text
    assert "valueerror" not in spoken_text  # D-148: kod tylko w Debug
    assert [name for name, _ in events][-1] == "final"
    assert events[-1][1]["route"] == "meta"
    assert events[-1][1].get("knowledge_answer", {}).get("failure_reason") == "ValueError"
    debug = client.get(f"/v1/admin/conversations/{conversation_id}/debug").json()
    assert debug["turns"][0]["debug"]["outcome"]["reason"] == "technical:ValueError"


def test_abandoned_turn_stops_the_knowledge_search() -> None:
    knowledge = TrackedSlowKnowledge()
    from bot_core.escalation import EscalationStore

    deps = TurnDeps(
        settings=settings(timeout_knowledge_s=5, timeout_first_sentence_s=6),
        classifier=StubClassifier(),
        knowledge=knowledge,
        escalation_store=EscalationStore(),
    )
    conversation = ConversationStore().create("text", "pers_lena", None, owner_account_id="test")

    async def abandon_after_filler() -> None:
        stream = run_turn(conversation, "Ile kosztuje karta?", deps)
        first = await anext(stream)
        assert first.kind == "filler"
        await stream.aclose()  # klient się rozłączył
        await asyncio.wait_for(knowledge.cancelled.wait(), timeout=1)

    asyncio.run(abandon_after_filler())


def test_reply_that_misses_first_sentence_budget_is_a_technical_apology(tmp_path: Path) -> None:
    from .auth_helpers import settings as auth_settings

    client = authed_client(
        tmp_path,
        app_settings=auth_settings(
            tmp_path, timeout_knowledge_s=5, timeout_first_sentence_s=0.3, chat_timeout_turn_s=0.3
        ),
        knowledge_client=SlowKnowledge(),
    )
    conversation_id = start(client)

    events = say(client, conversation_id, "Ile kosztuje karta?")

    spoken_text = spoken(events).lower()
    assert "problem techniczny" not in spoken_text
    assert "nie udało mi się teraz znaleźć odpowiedzi" in spoken_text
    assert "konsultant" in spoken_text
    assert events[-1][0] == "final"
    assert events[-1][1].get("knowledge_answer", {}).get("failure_reason") == "timeout:ragger"


class SlowAnswerer:
    """Generowanie odpowiedzi dłuższe niż limit tury (blokujące, jak klient OpenRouter)."""

    def prompt_for(self, channel: str) -> str:
        return "prompt"

    def answer(self, *args: Any, **kwargs: Any) -> Any:
        time.sleep(0.6)
        raise AssertionError("tura powinna zostać przerwana wcześniej")


def test_timeout_in_answer_generation_names_stage_and_keeps_intent() -> None:
    """Operator widzi, który etap zjadł limit, a intencja z klasyfikatora nie ginie."""
    from bot_core.classifier import Classification
    from bot_core.knowledge import Hit

    class BankingClassifier:
        def classify(self, text: str) -> Classification:
            return Classification(
                intent="banking_general", route="knowledge", confidence=0.95, search_query="karta"
            )

    class OneHit:
        async def search(
            self, query: str, *, groups: list[str], top_k: int, trace_id: str
        ) -> SearchResult:
            return SearchResult(status="ok", hits=[Hit("d", "Karta", "Opłata 0 zł", "s. 1", 1.0)])

    deps = TurnDeps(
        settings=settings(timeout_first_sentence_s=0.3, chat_timeout_turn_s=0.3),
        classifier=BankingClassifier(),
        knowledge=OneHit(),
        escalation_store=EscalationStore(),
        answerer=SlowAnswerer(),  # type: ignore[arg-type]
    )
    conversation = ConversationStore().create("text", "pers_marek", None, owner_account_id="test")

    async def run() -> Any:
        return [e async for e in run_turn(conversation, "Ile kosztuje karta?", deps)]

    events = asyncio.run(run())
    final = events[-1]
    assert final.knowledge_answer["failure_reason"] == "timeout:answer_llm"
    assert final.classification is not None
    assert final.classification.intent == "banking_general"
    trace = conversation.turns[-1].debug_trace
    assert trace is not None
    assert trace["outcome"]["reason"] == "technical:timeout:answer_llm"
    assert trace["outcome"]["intent"] == "banking_general"
    assert trace["timing"]["timeout_stage"] == "answer_llm"
    assert trace["timing"]["turn_limit_ms"] == 300
    stages = trace["timing"]["stages"]
    assert stages["ragger_ms"] is not None
    assert 0 < stages["answer_llm_ms"] <= 600


def test_meta_needs_a_whole_greeting_word_and_nothing_substantive(tmp_path: Path) -> None:
    client = client_app(tmp_path)

    for text in ("Halogeny", "Cześć, karta?"):
        conversation_id = start(client)
        assert say(client, conversation_id, text)[-1][1]["route"] == "knowledge", text
    for text in ("Cześć!", "Dziękuję bardzo", "Dzień dobry"):
        conversation_id = start(client)
        assert say(client, conversation_id, text)[-1][1]["route"] == "meta", text


def test_run_turn_continues_active_block_card_flow_without_knowledge() -> None:
    """Minimalny hook CORE-06: aktywny flow przejmuje turę (zgoda → commit)."""
    from bot_core.bank_client import FakeBankClient
    from bot_core.escalation import EscalationStore
    from bot_core.flows import FlowEngine, FlowStateStore

    bank = FakeBankClient()
    engine = FlowEngine(bank, FlowStateStore(), tool_timeout_s=2.0)
    knowledge = RecordingKnowledge()
    deps = TurnDeps(
        settings=settings(),
        classifier=StubClassifier(),
        knowledge=knowledge,
        escalation_store=EscalationStore(),
        flow_engine=engine,
    )
    conversation = ConversationStore().create("text", "pers_marek", None, owner_account_id="test")

    async def run() -> None:
        start_reply = await engine.start_flow("card_lost_stolen", conversation)
        assert start_reply.active is True
        events = [event async for event in run_turn(conversation, "tak", deps)]
        assert events[-1].kind == "final"
        assert events[-1].classification is not None
        assert events[-1].classification.route == "action"
        assert events[-1].classification.intent == "card_lost_stolen"
        spoken_text = " ".join(e.text or "" for e in events if e.kind == "sentence")
        assert "0012" in spoken_text
        assert knowledge.queries == []

    asyncio.run(run())


def test_run_turn_continue_flow_exception_returns_technical_without_classify() -> None:
    """IND-REV-07 + REV-05/VR-02: wyjątek → techniczny komunikat, store wyczyszczony."""
    from bot_core.bank_client import FakeBankClient
    from bot_core.flows import FlowEngine, FlowStateStore
    from bot_core.flows.types import FlowState

    class _BoomEngine(FlowEngine):
        async def continue_flow(self, conversation, text):  # type: ignore[no-untyped-def]
            # Po REV-05/VR-02 store jest pusty — zachowuj się jak silnik bez aktywnego flow.
            if self.store.get(conversation.conversation_id) is None:
                return None
            raise RuntimeError("simulated flow failure")

    from bot_core.escalation import EscalationStore

    bank = FakeBankClient()
    engine = _BoomEngine(bank, FlowStateStore(), tool_timeout_s=2.0)
    knowledge = RecordingKnowledge()
    deps = TurnDeps(
        settings=settings(),
        classifier=StubClassifier(),
        knowledge=knowledge,
        escalation_store=EscalationStore(),
        flow_engine=engine,
    )
    store = ConversationStore()
    conversation = store.create("text", "pers_marek", None, owner_account_id="test")
    engine.store.put(
        FlowState(
            flow_id="block_card",
            intent="card_lost_stolen",
            conversation_id=conversation.conversation_id,
            persona_id=conversation.persona_id,
            phase="awaiting_confirmation",
        )
    )

    async def run() -> None:
        events = [event async for event in run_turn(conversation, "tak", deps)]
        assert events[-1].kind == "final"
        spoken_text = " ".join(e.text or "" for e in events if e.kind == "sentence")
        assert "nie mogę teraz wykonać tego polecenia" in spoken_text.lower()
        assert "flow_continue" not in spoken_text.lower()  # D-148: kod tylko w Debug
        final = next(e for e in events if e.kind == "final")
        assert (final.knowledge_answer or {}).get("failure_reason") == "flow_continue"
        assert knowledge.queries == []
        assert engine.store.get(conversation.conversation_id) is None

        # Druga tura: bez stuck flow → StubClassifier → knowledge.
        second = [event async for event in run_turn(conversation, "Ile kosztuje bankomat?", deps)]
        assert second[-1].kind == "final"
        assert knowledge.queries  # search wykonane po cleanup

    asyncio.run(run())


def test_knowledge_over_soft_budget_still_answers_with_citation_and_flags_it(
    tmp_path: Path,
) -> None:
    # D-103 / R-11: przekroczenie budżetu nie kończy tury „nie mogę sprawdzić”.
    from .auth_helpers import settings as auth_settings

    client = authed_client(
        tmp_path,
        app_settings=auth_settings(
            tmp_path,
            budget_knowledge_s=0.1,
            timeout_knowledge_s=3,
            timeout_first_sentence_s=6,
            chat_timeout_knowledge_s=3,
            chat_timeout_turn_s=6,
        ),
        knowledge_client=SlowOverBudgetKnowledge(),
    )
    conversation_id = start(client)

    events = say(client, conversation_id, "Ile kosztuje wypłata z bankomatu za granicą?")

    names = [name for name, _ in events]
    assert names[0] == "filler"
    assert "nie mogę teraz tego sprawdzić" not in spoken(events).lower()
    assert "Źródło:" not in spoken(events)
    final = events[-1][1]
    assert final["citations"]
    assert final["latency_ms"]["ragger_over_budget_ms"] > 0


async def _spoken_for_channel(channel: str) -> str:
    """Wolny Ragger (0,4 s) przy limitach głosu 0,2 s i czatu 2 s (D-115)."""
    deps = TurnDeps(
        settings=settings(chat_timeout_knowledge_s=2.0, chat_timeout_turn_s=3.0),
        classifier=StubClassifier(),
        knowledge=SlowOverBudgetKnowledge(),
        escalation_store=EscalationStore(),
    )
    conversation = ConversationStore().create(channel, "pers_lena", None, owner_account_id="test")  # type: ignore[arg-type]
    events = [
        e
        async for e in run_turn(conversation, "Ile kosztuje wypłata z bankomatu za granicą?", deps)
    ]
    return " ".join(e.text or "" for e in events if e.kind == "sentence").lower()


def test_slow_knowledge_answers_in_chat_but_voice_keeps_its_shorter_limit() -> None:
    chat = asyncio.run(_spoken_for_channel("text"))
    voice = asyncio.run(_spoken_for_channel("voice"))
    assert "nie udało mi się teraz znaleźć odpowiedzi" not in chat and "źródło:" not in chat
    assert "nie udało mi się teraz znaleźć odpowiedzi" in voice
    assert "problem techniczny" not in voice


def test_closing_thanks_asks_for_more_help_and_does_not_end_the_call(tmp_path: Path) -> None:
    client = client_app(tmp_path)
    conversation_id = start(client)

    events = say(client, conversation_id, "Dziękuję bardzo.")

    sentences = [data["text"] for kind, data in events if kind == "sentence"]
    assert sentences == ["Proszę bardzo. Gdyby pojawiły się pytania, chętnie pomogę."]
    assert events[-1][1]["end_conversation"] is False


def test_bot_that_says_goodbye_ends_the_call_but_a_long_answer_does_not() -> None:
    from bot_core import responder

    assert responder.Reply(sentences=["Dziękuję za rozmowę. Do widzenia."]).end_conversation
    assert responder.Reply(sentences=["Nie ma za co. Do widzenia!"]).end_conversation
    long_answer = "Przelew krajowy kosztuje 0 zł, a szczegóły są w taryfie, do widzenia się z nią."
    assert not responder.Reply(sentences=[long_answer]).end_conversation
    assert not responder.Reply(sentences=["Czy mogę jeszcze w czymś pomóc?"]).end_conversation
