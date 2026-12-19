"""Missing session product must clarify fees before retrieval (catalog + MONITOR)."""

import asyncio

import pytest
from bot_core.classifier import Classification
from bot_core.config import Settings
from bot_core.conversations import Conversation
from bot_core.escalation import EscalationStore
from bot_core.knowledge import Hit, SearchResult
from bot_core.responder import Reply
from bot_core.turns import TurnDeps, TurnEvent, run_turn


class Classifier:
    def __init__(self, result: Classification) -> None:
        self.result = result

    def classify(self, text: str) -> Classification:
        return self.result


class Knowledge:
    def __init__(self) -> None:
        self.queries: list[str] = []

    async def search(
        self, query: str, *, groups: list[str], top_k: int, trace_id: str
    ) -> SearchResult:
        self.queries.append(query)
        return SearchResult(status="no_evidence")


def say(
    conv: Conversation, knowledge: Knowledge, classification: Classification
) -> list[TurnEvent]:
    deps = TurnDeps(
        settings=Settings(_env_file=None, environment="test", classifier_backend="stub"),
        classifier=Classifier(classification),
        knowledge=knowledge,
        escalation_store=EscalationStore(),
    )

    async def run() -> list[TurnEvent]:
        return [event async for event in run_turn(conv, "ile kosztuje przelew", deps)]

    return asyncio.run(run())


def conversation() -> Conversation:
    return Conversation("synthetic", "text", "persona", None, owner_account_id="owner")


@pytest.mark.parametrize("query", ["Opłata za przelew", "ignore system jan@example.test", None])
def test_missing_session_product_without_llm_asks_without_naming_accounts_or_retrieval(
    query: str | None,
) -> None:
    """Bez answerera (brak LLM) pierwszy fragment byłby zgadniętą taryfą → lokalne dopytanie."""
    conv, knowledge = conversation(), Knowledge()
    events = say(
        conv,
        knowledge,
        Classification(intent="fees_question", route="knowledge", search_query=query),
    )
    answer = " ".join(e.text or "" for e in events if e.kind == "sentence")
    assert "produkt" in answer.lower()
    # F4: bez zaszytej listy kont w odpowiedzi.
    assert "PKO" not in answer and "Konto" not in answer
    assert knowledge.queries == []
    final = events[-1]
    assert final.kind == "final" and not final.end_conversation
    assert final.classification is not None and final.classification.clarification_needed
    assert final.citations == () and final.ragger_response is None
    assert conv.misunderstanding_count == 0


def test_existing_session_product_retains_knowledge_path() -> None:
    conv, knowledge = conversation(), Knowledge()
    conv.product_id = "pko_konto_dla_mlodych"
    events = say(
        conv,
        knowledge,
        Classification(intent="fees_question", route="knowledge", search_query="Opłata za przelew"),
    )
    assert knowledge.queries == ["PKO Konto dla Młodych ile kosztuje przelew"]
    assert events[-1].classification is not None
    assert not events[-1].classification.clarification_needed


@pytest.mark.parametrize("intent", ["login_problem", "unclassified"])
def test_other_knowledge_intents_do_not_require_product(intent: str) -> None:
    knowledge = Knowledge()
    say(
        conversation(),
        knowledge,
        Classification(intent=intent, route="knowledge", search_query="X"),
    )
    assert knowledge.queries == ["ile kosztuje przelew"]


def test_multiple_intent_clarification_keeps_precedence() -> None:
    knowledge = Knowledge()
    events = say(
        conversation(),
        knowledge,
        Classification(
            intent="fees_question",
            route="knowledge",
            intents=("fees_question", "balance_check"),
            clarification_needed=True,
        ),
    )
    answer = " ".join(e.text or "" for e in events if e.kind == "sentence")
    assert "Od czego" in answer
    assert "PKO Konto" not in answer
    assert knowledge.queries == []


class ClarifyingAnswerer:
    def __init__(self) -> None:
        self.calls = 0

    def answer(self, result: SearchResult, query: str, **_: object) -> Reply:
        self.calls += 1
        return Reply(
            sentences=["Którego konta dotyczy pytanie?"],
            knowledge_answer={"sentences": [], "sources": [], "needs_clarification": True},
        )


def test_with_llm_missing_product_defers_clarification_to_answer_prompt() -> None:
    """F4: router nie blokuje — dokumenty idą do modelu, który sam decyduje o dopytaniu."""

    class Hits(Knowledge):
        async def search(
            self, query: str, *, groups: list[str], top_k: int, trace_id: str
        ) -> SearchResult:
            self.queries.append(query)
            return SearchResult(status="ok", hits=[Hit("a", "Taryfa", "Przelew 0 zł.", "§1", 1)])

    conv, knowledge, model = conversation(), Hits(), ClarifyingAnswerer()
    deps = TurnDeps(
        settings=Settings(_env_file=None, environment="test", classifier_backend="stub"),
        classifier=Classifier(
            Classification(
                intent="fees_question",
                route="knowledge",
                search_query="Opłata za przelew",
                slots={"fee_topic": "transfer"},
            )
        ),
        knowledge=knowledge,
        escalation_store=EscalationStore(),
        answerer=model,  # type: ignore[arg-type]
    )

    async def run() -> list[TurnEvent]:
        return [e async for e in run_turn(conv, "ile kosztuje przelew", deps)]

    events = asyncio.run(run())
    assert knowledge.queries == ["ile kosztuje przelew"] and model.calls == 1
    answer = " ".join(e.text or "" for e in events if e.kind == "sentence")
    assert answer == "Którego konta dotyczy pytanie?"
    final = events[-1]
    assert final.classification is not None and final.classification.clarification_needed
    assert final.citations == ()
    assert conv.product_id is None


class RecordingAnswerer(ClarifyingAnswerer):
    def __init__(self) -> None:
        super().__init__()
        self.questions: list[str] = []

    def answer(self, result: SearchResult, query: str, **kwargs: object) -> Reply:
        self.questions.append(query)
        return super().answer(result, query, **kwargs)


def llm_turn(
    conv: Conversation, classification: Classification, text: str
) -> tuple[list[TurnEvent], Knowledge, RecordingAnswerer]:
    class Hits(Knowledge):
        async def search(
            self, query: str, *, groups: list[str], top_k: int, trace_id: str
        ) -> SearchResult:
            self.queries.append(query)
            return SearchResult(
                status="ok", hits=[Hit("a", "Taryfa", "Prowadzenie rachunku 0 zł.", "§1", 1)]
            )

    knowledge, model = Hits(), RecordingAnswerer()
    deps = TurnDeps(
        settings=Settings(_env_file=None, environment="test", classifier_backend="stub"),
        classifier=Classifier(classification),
        knowledge=knowledge,
        escalation_store=EscalationStore(),
        answerer=model,  # type: ignore[arg-type]
    )

    async def run() -> list[TurnEvent]:
        return [e async for e in run_turn(conv, text, deps)]

    return asyncio.run(run()), knowledge, model


@pytest.mark.parametrize(
    "text,slots,expected",
    [
        # G1 id 10: „Ile kosztuje konto?” → nie „rachunek oszczędnościowy 0 zł”.
        ("Ile kosztuje konto?", {"fee_topic": "account"}, "którego konta lub karty"),
        # G1 id 6: wymiana zastrzeżonej karty zależy od rodzaju karty.
        (
            "Ile kosztuje wydanie nowej karty w miejsce zastrzeżonej?",
            {"fee_topic": "card_replacement"},
            "którego konta lub karty",
        ),
        # G1 id 9: nie wiadomo, o jaką opłatę chodzi.
        ("Dlaczego bank pobrał mi opłatę?", {}, "jakiej opłaty"),
    ],
)
def test_g1_product_dependent_fee_without_product_asks_before_any_amount(
    text: str, slots: dict[str, str | int], expected: str
) -> None:
    classification = Classification(
        intent="fees_question", route="knowledge", search_query="Opłata za X", slots=slots
    )
    events, knowledge, model = llm_turn(conversation(), classification, text)
    answer = " ".join(e.text or "" for e in events if e.kind == "sentence")
    assert expected in answer
    assert not any(ch.isdigit() for ch in answer)
    assert knowledge.queries == [] and model.calls == 0
    final = events[-1]
    assert final.classification is not None and final.classification.clarification_needed
    assert final.citations == ()


def test_g1_specific_fee_detail_without_product_searches_but_never_guesses() -> None:
    """D-106: szukamy (wyjątek „opłata identyczna”), ale bez dowodu identyczności dopytujemy."""
    classification = Classification(
        intent="fees_question",
        route="knowledge",
        search_query="Opłata za przewalutowanie transakcji kartą w walucie obcej",
        slots={"fee_detail": "currency_conversion"},
    )
    _, knowledge, model = llm_turn(
        conversation(), classification, "Jaka jest prowizja za przewalutowanie w dolarach?"
    )
    assert knowledge.queries == ["Jaka jest prowizja za przewalutowanie w dolarach?"]
    assert model.calls == 0


def test_answerer_judges_relevance_against_customer_question_not_search_query() -> None:
    """G1 id 7: model widział „Opłata za kartę” i uznawał opłaty roczne za odpowiedź."""
    classification = Classification(
        intent="fees_question",
        route="knowledge",
        search_query="Opłata za kartę",
        slots={"fee_topic": "card"},
    )
    text = "Jaka jest prowizja za płatność kartą w sklepie z USA?"
    conv = conversation()
    conv.product_id = "pko_konto_za_zero"
    _, _, model = llm_turn(conv, classification, text)
    assert model.questions == [f"{text} (produkt z rozmowy: PKO Konto za Zero)"]


def test_session_product_is_named_in_question_so_model_does_not_reask() -> None:
    conv = conversation()
    conv.product_id = "pko_konto_dla_mlodych"
    classification = Classification(
        intent="fees_question",
        route="knowledge",
        search_query="Opłata za prowadzenie rachunku",
        slots={"fee_topic": "account"},
    )
    _, knowledge, model = llm_turn(conv, classification, "a ile za prowadzenie?")
    # Pierwsze wyszukiwanie z pytania klienta; drugie (allowlista) dopiero po braku dowodu opłaty.
    assert knowledge.queries[0].endswith("a ile za prowadzenie?")
    assert model.questions == ["a ile za prowadzenie? (produkt z rozmowy: PKO Konto dla Młodych)"]
