"""CORE-08: observable answer and actual outbound fake HTTP, no paid calls."""

import json
from typing import Any

import httpx
import pytest
from bot_core.answer import KnowledgeAnswerer
from bot_core.bank_client import PromptSafeResult
from bot_core.knowledge import Hit, SearchResult
from bot_core.openrouter import OpenRouterClient

HIT = Hit("fees", "Taryfa opłat", "Wypłata kosztuje 10 złotych.", "§ 4", 1)


def answerer(arguments: dict[str, Any], requests: list[dict[str, Any]]) -> KnowledgeAnswerer:
    def handle(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        requests.append(body)
        name = body["tool_choice"]["function"]["name"]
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
                                    "function": {"name": name, "arguments": json.dumps(arguments)},
                                }
                            ]
                        },
                    }
                ],
                "usage": {"cost": 0.001},
            },
        )

    return KnowledgeAnswerer(OpenRouterClient("synthetic", transport=httpx.MockTransport(handle)))


def test_fees_answer_cites_only_retrieved_source_and_masks_input() -> None:
    requests: list[dict[str, Any]] = []
    model = answerer(
        {"sentences": ["Wypłata kosztuje dziesięć złotych."], "sources": [0]}, requests
    )
    reply = model.answer(SearchResult("ok", [HIT]), "mój PESEL 44051401359", channel="voice")
    assert len(reply.sentences) == 1
    assert reply.sentences[0].endswith("wypłata kosztuje dziesięć złotych.")
    assert "Taryfa opłat" in reply.sentences[0]
    assert reply.citations == [HIT]
    wire = json.dumps(requests, ensure_ascii=False)
    assert "44051401359" not in wire
    assert "dziesięć" in reply.sentences[0]
    assert "persona" not in requests[0]["messages"][1]["content"]


@pytest.mark.parametrize("status,hits", [("no_evidence", []), ("ok", []), ("no_evidence", [HIT])])
def test_no_evidence_never_calls_model(status: Any, hits: list[Hit]) -> None:
    requests: list[dict[str, Any]] = []
    reply = answerer({}, requests).answer(SearchResult(status, hits), "opłaty")
    assert "Nie mam tej informacji" in reply.sentences[0]
    assert reply.citations == []
    assert requests == []


@pytest.mark.parametrize(
    "arguments",
    [
        {"sentences": ["opłata"], "sources": [99]},
        {"sentences": ["opłata"], "sources": []},
        {"sentences": [], "sources": [0]},
        {"sentences": ["opłata"], "sources": [True]},
        {"sentences": ["opłata"], "sources": [0], "action": "commit"},
    ],
)
def test_invalid_or_unsupported_answer_fails_closed(arguments: dict[str, Any]) -> None:
    reply = answerer(arguments, []).answer(SearchResult("ok", [HIT]), "opłaty")
    assert reply.citations == []
    assert "Nie mam tej informacji" in reply.sentences[0]


def test_bank_results_only_use_prompt_safe_view_and_no_full_iban_output() -> None:
    requests: list[dict[str, Any]] = []
    model = answerer(
        {"sentences": ["Numer PL61109010140000071219812874."], "sources": [0]}, requests
    )
    tool = PromptSafeResult(True, '{"last4":"*4321"}', {"pin": "9911", "private": "RAW-PERSONA"})
    reply = model.answer(SearchResult("ok", [HIT]), "opłaty", tool_results=(tool,))
    wire = json.dumps(requests)
    assert "RAW-PERSONA" not in wire
    assert "9911" not in wire
    assert "*4321" in wire
    assert "PL61109010140000071219812874" not in " ".join(reply.sentences)


def test_blik_query_without_blik_in_hits_still_calls_llm() -> None:
    requests: list[dict[str, Any]] = []
    hit = Hit(
        "fees",
        "Przelewy",
        "Przelew SEPA w euro: prowizja 9,90 PLN. Przelew krajowy: 0 PLN.",
        "§ 2",
        1.0,
    )
    reply = answerer(
        {"sentences": ["Nie znam opłaty BLIK w taryfie."], "sources": [0]}, requests
    ).answer(SearchResult("ok", [hit]), "ile kosztuje przelew blik?")
    assert len(requests) == 1
    assert "blik" in requests[0]["messages"][1]["content"].lower()
    assert reply.sentences[0].endswith("nie znam opłaty BLIK w taryfie.")


def test_unavailable_knowledge_does_not_call_model() -> None:
    requests: list[dict[str, Any]] = []
    reply = answerer({}, requests).answer(SearchResult("unavailable", [HIT]), "opłaty")
    assert "nie mogę teraz" in reply.sentences[0]
    assert requests == []


def _hits(n: int) -> list[Hit]:
    return [
        Hit(f"doc{i}", f"Dokument {i}", f"Treść {i}.", f"§ {i}", 1.0 - i / 10) for i in range(n)
    ]


def test_text_channel_citation_has_locator_and_voice_channel_does_not() -> None:
    arguments = {"sentences": ["Wypłata kosztuje dziesięć złotych."], "sources": [0]}
    text = answerer(arguments, []).answer(SearchResult("ok", [HIT]), "opłaty", channel="text")
    voice = answerer(arguments, []).answer(SearchResult("ok", [HIT]), "opłaty", channel="voice")
    # Bez końcowej linii „Źródło:”: lokalizację pokazuje panel „Źródła”.
    assert "Źródło" not in " ".join(text.sentences + voice.sentences)
    assert text.sentences[0].startswith(
        ("Na podstawie dokumentu „Taryfa opłat”, ", "Powołując się na dokument „Taryfa opłat”, ")
    )
    assert voice.sentences[0].startswith(
        ("Na podstawie dokumentu Taryfa opłat, ", "Powołując się na dokument Taryfa opłat, ")
    )
    assert "Taryfa opłat" in voice.sentences[0]


def test_duplicate_source_indices_cite_each_document_once_in_model_order() -> None:
    hits = _hits(3)
    reply = answerer({"sentences": ["Odpowiedź."], "sources": [2, 0, 2]}, []).answer(
        SearchResult("ok", hits), "pytanie", channel="text"
    )
    assert reply.citations == [hits[2], hits[0]]
    assert len(reply.sentences) == 1
    assert reply.sentences[0].startswith(
        (
            "Na podstawie dokumentów „Dokument 2” i „Dokument 0”,",
            "Powołując się na dokumenty „Dokument 2” i „Dokument 0”,",
        )
    )


def test_distinct_hits_with_same_doc_and_locator_are_cited_once() -> None:
    first = Hit("oplaty", "oplaty", "Pierwszy fragment.", "s. 1", 0.9)
    second = Hit("oplaty", "oplaty", "Drugi fragment.", "s. 1", 0.8)
    other = Hit("oplaty", "oplaty", "Trzeci fragment.", "s. 2", 0.7)
    reply = answerer({"sentences": ["Odpowiedź."], "sources": [0, 1, 2]}, []).answer(
        SearchResult("ok", [first, second, other]), "pytanie", channel="text"
    )
    assert reply.citations == [first, other]
    assert len(reply.sentences) == 1
    assert reply.sentences[0].count("„oplaty”") == 1  # jeden tytuł, bez powtórzeń


def test_voice_citation_with_same_rendered_source_is_cited_once() -> None:
    first = Hit("oplaty", "oplaty", "Pierwszy fragment.", "s. 1", 0.9)
    other_page = Hit("oplaty", "oplaty", "Drugi fragment.", "s. 2", 0.8)
    reply = answerer({"sentences": ["Odpowiedź."], "sources": [0, 1]}, []).answer(
        SearchResult("ok", [first, other_page]), "pytanie", channel="voice"
    )
    assert len(reply.sentences) == 1 and "oplaty" in reply.sentences[0].casefold()
    assert reply.citations == [first]


def test_model_only_sees_three_documents_and_cannot_cite_a_fourth() -> None:
    requests: list[dict[str, Any]] = []
    hits = _hits(5)
    reply = answerer({"sentences": ["Odpowiedź."], "sources": [3]}, requests).answer(
        SearchResult("ok", hits), "pytanie"
    )
    sent = json.loads(requests[0]["messages"][1]["content"])["documents"]
    assert [d["source"] for d in sent] == [0, 1, 2]
    assert "Treść 3." not in json.dumps(requests, ensure_ascii=False)
    assert reply.citations == []
    assert "Nie mam tej informacji" in reply.sentences[0]


# --- F2: zero zmyślania kwot bez dowodu z Raggera -----------------------------------

FEE_HIT = Hit(
    "tariff",
    "Taryfa opłat — Konto za Zero",
    "Wypłata z bankomatu za granicą kosztuje 3% kwoty, nie mniej niż 10,50 zł.",
    "s. 4",
    1,
)
FREE_HIT = Hit("free", "Taryfa", "Wypłata z bankomatów w Polsce jest bezpłatna.", "s. 2", 1)
OTHER_HIT = Hit("other", "Taryfa kart", "Wydanie karty kosztuje 25 zł.", "s. 9", 1)


def _ask(sentences: list[str], hits: list[Hit], sources: list[int], **kw: Any) -> Any:
    return answerer({"sentences": sentences, "sources": sources}, []).answer(
        SearchResult("ok", hits), kw.pop("query", "ile kosztuje wypłata za granicą"), **kw
    )


@pytest.mark.parametrize(
    "sentence",
    [
        "Wypłata za granicą kosztuje 5 zł.",  # kwota wymyślona
        "Wypłata kosztuje 3% kwoty, minimum 12 zł.",  # jedna liczba poprawna, druga nie
        "Za wypłatę zapłacisz 2,5% kwoty.",  # zmieniony procent
    ],
)
def test_amount_absent_from_cited_source_becomes_dont_know(sentence: str) -> None:
    reply = _ask([sentence], [FEE_HIT], [0])

    assert "Nie mam tej informacji" in reply.sentences[0]
    assert reply.citations == []
    assert not any(ch.isdigit() for ch in " ".join(reply.sentences))


def test_amount_only_in_uncited_hit_is_not_evidence() -> None:
    reply = _ask(["Wypłata za granicą kosztuje 25 zł."], [FEE_HIT, OTHER_HIT], [0])

    assert "Nie mam tej informacji" in reply.sentences[0]


def test_amount_from_users_question_is_not_confirmed() -> None:
    reply = _ask(
        ["Tak, opłata wynosi 7 zł."], [FEE_HIT], [0], query="czy opłata za granicą to 7 zł?"
    )

    assert "Nie mam tej informacji" in reply.sentences[0]


def test_rejected_answer_stays_visible_to_operator() -> None:
    reply = _ask(["Wypłata kosztuje 5 zł."], [FEE_HIT], [0])

    assert reply.knowledge_answer == {
        "sentences": ["Wypłata kosztuje 5 zł."],
        "sources": [0],
        "rejected": "ungrounded_number",
    }


def test_final_knowledge_answer_frame_is_authoritative_for_amounts() -> None:
    """H2/W7: prawda o kwocie = ramka answer (`knowledge_answer`), nie chwilowy tekst."""
    amount_sentence = "Wypłata za granicą kosztuje 3% kwoty, nie mniej niż 10,50 zł."
    reply = _ask([amount_sentence], [FEE_HIT], [0])

    assert reply.knowledge_answer is not None
    assert "rejected" not in reply.knowledge_answer
    assert reply.knowledge_answer["sentences"] == reply.sentences[:1]
    assert amount_sentence[1:] in reply.sentences[0]
    # Spełnione zdanie z cytatem nie może wnieść innej kwoty niż ramka answer.
    spoken = " ".join(reply.sentences)
    for other in ("5 zł", "15 zł", "99 zł"):
        assert other not in spoken
    assert "10,50" in reply.knowledge_answer["sentences"][0]


@pytest.mark.parametrize(
    ("sentence", "channel", "hit"),
    [
        ("Wypłata za granicą kosztuje 3% kwoty, nie mniej niż 10,50 zł.", "text", FEE_HIT),
        ("Minimalna opłata to 10.50 zł.", "text", FEE_HIT),
        (
            "Wypłata kosztuje trzy procent kwoty, nie mniej niż dziesięć złotych "
            "pięćdziesiąt groszy.",
            "voice",
            FEE_HIT,
        ),
        ("Wypłata w Polsce kosztuje zero złotych.", "voice", FREE_HIT),
        ("Jedna z opcji to wypłata w Polsce, która jest bezpłatna.", "text", FREE_HIT),
        ("Dotyczy to PKO Konta za Zero.", "text", FEE_HIT),
    ],
)
def test_grounded_amounts_are_answered_with_citation(sentence: str, channel: Any, hit: Hit) -> None:
    reply = _ask([sentence], [hit], [0], channel=channel)

    assert reply.sentences[0].endswith(sentence[1:])
    assert reply.citations == [hit]


def test_voice_amount_in_words_not_in_source_is_rejected() -> None:
    reply = _ask(["Wypłata kosztuje piętnaście złotych."], [FEE_HIT], [0], channel="voice")

    assert "Nie mam tej informacji" in reply.sentences[0]


# F4: niepewność → dopytanie z promptu, nie zgadywanie.
HIT_A = Hit("a", "Taryfa konta A", "Przelew kosztuje 0 złotych.", "§ 1", 1)
HIT_B = Hit("b", "Taryfa konta B", "Przelew kosztuje 5 złotych.", "§ 2", 1)


def test_ambiguous_documents_yield_clarifying_question_without_citations() -> None:
    requests: list[dict[str, Any]] = []
    model = answerer(
        {
            "sentences": ["Którego konta dotyczy pytanie: konta A czy konta B?"],
            "sources": [],
            "needs_clarification": True,
        },
        requests,
    )
    reply = model.answer(SearchResult("ok", [HIT_A, HIT_B]), "ile kosztuje przelew")
    assert reply.sentences == ["Którego konta dotyczy pytanie: konta A czy konta B?"]
    assert reply.citations == []
    assert reply.knowledge_answer is not None
    assert reply.knowledge_answer["needs_clarification"] is True


def test_clarifying_question_with_invented_amount_becomes_dont_know() -> None:
    model = answerer(
        {
            "sentences": ["Czy chodzi o konto za 7 złotych miesięcznie?"],
            "sources": [],
            "needs_clarification": True,
        },
        [],
    )
    reply = model.answer(SearchResult("ok", [HIT_A, HIT_B]), "ile kosztuje przelew")
    assert "Nie mam tej informacji" in reply.sentences[0]
    assert reply.citations == []


def test_answer_without_sources_and_without_clarification_still_fails_closed() -> None:
    model = answerer({"sentences": ["Przelew jest darmowy."], "sources": []}, [])
    reply = model.answer(SearchResult("ok", [HIT_A]), "ile kosztuje przelew")
    assert "Nie mam tej informacji" in reply.sentences[0]


def test_uncertainty_rules_cannot_be_dropped_by_profile_prompt() -> None:
    requests: list[dict[str, Any]] = []
    model = answerer({"sentences": ["Przelew kosztuje 0 złotych."], "sources": [0]}, requests)
    model.answer(
        SearchResult("ok", [HIT_A]), "ile kosztuje przelew", system_prompt="Mów jak pirat."
    )
    system = requests[0]["messages"][0]["content"]
    assert system.startswith("Mów jak pirat.")
    assert "needs_clarification" in system and "Nie zgaduj" in system
    schema = requests[0]["tools"][0]["function"]["parameters"]
    assert set(schema["required"]) == {"sentences", "sources", "needs_clarification"}


def test_g1_relevance_rules_reach_every_answer_prompt() -> None:
    """G1 id 7/8: kwoty za inną czynność nie mogą uchodzić za odpowiedź (każdy profil)."""
    requests: list[dict[str, Any]] = []
    model = answerer({"sentences": [], "sources": []}, requests)
    model.answer(
        SearchResult("ok", [HIT_A]), "ile kosztuje Express Elixir", system_prompt="Krótko."
    )
    system = requests[0]["messages"][0]["content"]
    assert "dokładnie tej czynności" in system and "Express Elixir to nie SEPA" in system
    assert json.loads(requests[0]["messages"][1]["content"])["question"] == (
        "ile kosztuje Express Elixir"
    )


# --- SB-answer-attribution: odpowiedź z wiedzy zaczyna się od przypisania źródła ---------


def _answer(
    sentences: list[str], hits: list[Hit], sources: list[int], channel: Any = "text"
) -> Any:
    return _ask(sentences, hits, sources, channel=channel)


def test_attribution_names_cited_document_first_in_chat() -> None:
    reply = _answer(["Wypłata kosztuje dziesięć złotych."], [HIT], [0])
    first = reply.sentences[0]
    assert first.startswith(
        ("Na podstawie dokumentu „Taryfa opłat”, ", "Powołując się na dokument „Taryfa opłat”, ")
    )
    assert first.endswith("wypłata kosztuje dziesięć złotych.")
    assert reply.knowledge_answer["attribution"] == "„Taryfa opłat”"


def test_attribution_is_at_most_two_titles_from_cited_sources_only() -> None:
    hits = _hits(3)
    reply = _answer(["Odpowiedź."], hits, [0, 1, 2])
    first = reply.sentences[0]
    assert "„Dokument 0” i „Dokument 1”" in first
    assert "Dokument 2" not in first
    uncited = _answer(["Odpowiedź."], hits, [1])
    assert "Dokument 0" not in uncited.sentences[0]


def test_voice_attribution_uses_short_title_never_slug_or_filename() -> None:
    slug = Hit("d", "karta--regulamin-wydawania-kart.pdf", "Treść.", "s. 1", 1)
    long = Hit(
        "t",
        "Tabela 3. Taryfa opłat i prowizji — PKO Konto bez Granic, obowiązuje od stycznia",
        "Treść.",
        "s. 2",
        1,
    )
    spoken = _answer(["Odpowiedź."], [slug, long], [0, 1], channel="voice").sentences[0]
    assert ".pdf" not in spoken and "--" not in spoken and "Tabela" not in spoken
    assert "„" not in spoken
    assert "Taryfa opłat i prowizji" in spoken
    assert "obowiązuje od stycznia" not in spoken


def test_voice_title_longer_than_sixty_chars_is_cut_at_word_boundary() -> None:
    from bot_core.answer import short_voice_title

    title = "Regulamin świadczenia usług bankowości elektronicznej dla klientów indywidualnych"
    assert len(title) > 60
    short = short_voice_title(title)
    assert len(short) <= 60 and title.startswith(short)


def test_no_attribution_without_knowledge_answer() -> None:
    refusal = _answer(["Wypłata kosztuje 5 zł."], [FEE_HIT], [0])  # nieugruntowana kwota
    assert "Nie mam tej informacji" in refusal.sentences[0]
    assert "Na podstawie" not in refusal.sentences[0] and "Powołując" not in refusal.sentences[0]
    clarify = answerer(
        {
            "sentences": ["Którego konta dotyczy pytanie?"],
            "sources": [],
            "needs_clarification": True,
        },
        [],
    ).answer(SearchResult("ok", [HIT_A, HIT_B]), "ile kosztuje przelew")
    assert clarify.sentences == ["Którego konta dotyczy pytanie?"]


def test_attribution_not_duplicated_and_keeps_proper_noun_capital() -> None:
    again = _answer(["Na podstawie regulaminu opłata wynosi dziesięć złotych."], [HIT], [0])
    assert again.sentences[0].count("Na podstawie") == 1
    proper = _answer(["Visa wymaga aktywacji."], [HIT], [0])
    assert proper.sentences[0].endswith(", Visa wymaga aktywacji.")
    acronym = _answer(["BLIK jest bezpłatny."], [HIT], [0])
    assert acronym.sentences[0].endswith(", BLIK jest bezpłatny.")
