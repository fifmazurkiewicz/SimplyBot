"""CORE-08: observable answer and actual outbound fake HTTP, no paid calls."""

import json
from typing import Any

import httpx
import pytest
from bot_core.answer import KnowledgeAnswerer
from bot_core.bank_client import PromptSafeResult
from bot_core.knowledge import Hit, SearchResult
from bot_core.openrouter import OpenRouterClient

from .llm_mock import structured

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

    return KnowledgeAnswerer(OpenRouterClient("synthetic", transport=structured(handle)))


def test_fees_answer_cites_only_retrieved_source_and_masks_input() -> None:
    requests: list[dict[str, Any]] = []
    model = answerer(
        {"sentences": ["Wypłata kosztuje dziesięć złotych."], "sources": [0]}, requests
    )
    reply = model.answer(SearchResult("ok", [HIT]), "mój PESEL 44051401359", channel="voice")
    assert reply.sentences == ["Wypłata kosztuje dziesięć złotych."]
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
    assert reply.sentences[0] == "Nie znam opłaty BLIK w taryfie."


def test_unavailable_knowledge_does_not_call_model() -> None:
    requests: list[dict[str, Any]] = []
    reply = answerer({}, requests).answer(SearchResult("unavailable", [HIT]), "opłaty")
    assert "nie mogę teraz" in reply.sentences[0]
    assert requests == []


def _hits(n: int) -> list[Hit]:
    return [
        Hit(f"doc{i}", f"Dokument {i}", f"Treść {i}.", f"§ {i}", 1.0 - i / 10) for i in range(n)
    ]


def test_text_and_voice_replies_have_no_source_line_but_keep_citations() -> None:
    arguments = {"sentences": ["Wypłata kosztuje dziesięć złotych."], "sources": [0]}
    text = answerer(arguments, []).answer(SearchResult("ok", [HIT]), "opłaty", channel="text")
    voice = answerer(arguments, []).answer(SearchResult("ok", [HIT]), "opłaty", channel="voice")
    assert text.sentences == ["Wypłata kosztuje dziesięć złotych."]
    assert not any(s.startswith("Źródło:") for s in text.sentences)
    assert text.citations == [HIT]
    assert voice.sentences == ["Wypłata kosztuje dziesięć złotych."]
    assert voice.citations == [HIT]


def test_duplicate_source_indices_cite_each_document_once_in_model_order() -> None:
    hits = _hits(3)
    reply = answerer({"sentences": ["Odpowiedź."], "sources": [2, 0, 2]}, []).answer(
        SearchResult("ok", hits), "pytanie", channel="text"
    )
    assert reply.citations == [hits[2], hits[0]]
    assert reply.sentences == ["Odpowiedź."]


def test_distinct_hits_with_same_doc_and_locator_are_cited_once() -> None:
    first = Hit("oplaty", "oplaty", "Pierwszy fragment.", "s. 1", 0.9, chunk_id="c1")
    second = Hit("oplaty", "oplaty", "Drugi fragment.", "s. 1", 0.8, chunk_id="c2")
    other = Hit("oplaty", "oplaty", "Trzeci fragment.", "s. 2", 0.7)
    reply = answerer({"sentences": ["Odpowiedź."], "sources": [0, 1, 2]}, []).answer(
        SearchResult("ok", [first, second, other]), "pytanie", channel="text"
    )
    assert reply.citations == [first, other]
    assert reply.sentences == ["Odpowiedź."]


def test_voice_cites_each_distinct_page_without_source_lines() -> None:
    first = Hit("oplaty", "oplaty", "Pierwszy fragment.", "s. 1", 0.9)
    other_page = Hit("oplaty", "oplaty", "Drugi fragment.", "s. 2", 0.8)
    reply = answerer({"sentences": ["Odpowiedź."], "sources": [0, 1]}, []).answer(
        SearchResult("ok", [first, other_page]), "pytanie", channel="voice"
    )
    assert reply.sentences == ["Odpowiedź."]
    assert reply.citations == [first, other_page]


def _sent_documents(requests: list[dict[str, Any]]) -> list[dict[str, Any]]:
    documents: list[dict[str, Any]] = json.loads(requests[0]["messages"][1]["content"])["documents"]
    return documents


def test_model_sees_ten_documents_by_default_and_cannot_cite_an_eleventh() -> None:
    requests: list[dict[str, Any]] = []
    reply = answerer({"sentences": ["Odpowiedź."], "sources": [10]}, requests).answer(
        SearchResult("ok", _hits(12)), "pytanie"
    )
    assert [d["source"] for d in _sent_documents(requests)] == list(range(10))
    assert "Treść 10." not in json.dumps(requests, ensure_ascii=False)
    assert reply.citations == []
    assert "Nie mam tej informacji" in reply.sentences[0]


def test_document_limit_is_configurable() -> None:
    requests: list[dict[str, Any]] = []
    model = answerer({"sentences": ["Odpowiedź."], "sources": [0]}, requests)
    model.max_docs = 2
    model.answer(SearchResult("ok", _hits(5)), "pytanie")
    assert [d["source"] for d in _sent_documents(requests)] == [0, 1]


def test_context_char_limit_drops_lowest_ranked_but_keeps_first_document() -> None:
    requests: list[dict[str, Any]] = []
    model = answerer({"sentences": ["Odpowiedź."], "sources": [0]}, requests)
    model.max_context_chars = 100
    big = [Hit(f"d{i}", f"Dok {i}", "x" * 80, "s. 1", 1) for i in range(4)]
    reply = model.answer(SearchResult("ok", big), "pytanie")
    assert [d["source"] for d in _sent_documents(requests)] == [0]
    assert reply.citations == [big[0]]


def test_only_actually_cited_documents_are_attributed_among_many() -> None:
    hits = _hits(6)
    reply = answerer({"sentences": ["Odpowiedź."], "sources": [4]}, []).answer(
        SearchResult("ok", hits), "pytanie", channel="text"
    )
    assert reply.citations == [hits[4]]
    assert reply.sentences == ["Odpowiedź."]


def test_number_guard_checks_all_passed_documents_not_only_cited_ones() -> None:
    other = Hit("o", "Taryfa Aurum", "Wypłata za granicą kosztuje 7 zł.", "s. 2", 1)
    cited = Hit("c", "Taryfa Młodzi", "Opłaty zależą od produktu.", "s. 1", 1)
    ok = _ask(["Wypłata kosztuje 7 zł."], [cited, other], [0])
    assert ok.citations == [cited]
    bad = _ask(["Wypłata kosztuje 99 zł."], [cited, other], [0])
    assert bad.citations == []


def test_system_prompt_requires_checking_document_titles_against_asked_product() -> None:
    requests: list[dict[str, Any]] = []
    answerer({"sentences": ["Odpowiedź."], "sources": [0]}, requests).answer(
        SearchResult("ok", [HIT]), "pytanie", channel="voice"
    )
    system = requests[0]["messages"][0]["content"]
    assert "Sprawdź tytuł i nagłówki każdego dokumentu" in system
    assert "o produkcie, o który pyta klient" in system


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
    assert reply.knowledge_answer["sentences"] == [amount_sentence]
    assert amount_sentence in reply.sentences[0]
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

    assert reply.sentences[0] == sentence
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
    schema = requests[0]["response_format"]["json_schema"]["schema"]
    assert requests[0]["response_format"]["type"] == "json_schema"
    assert list(schema["properties"])[0] == "sentences"
    assert set(schema["required"]) == {
        "sentences",
        "sources",
        "needs_clarification",
        "reason",
    }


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


PDF_URL = "https://www.pkobp.pl/api/public/579de311-8815-4c5a-9f3e-5ca7cf0412c3-ab12.pdf"
GUIDE_HIT = Hit(
    "guide",
    "Przewodnik - aplikacja mobilna",
    "Kartę można czasowo zablokować w aplikacji mobilnej.",
    "s. 3",
    1,
    url=PDF_URL,
)


def test_answer_with_source_link_containing_uuid_digits_is_not_rejected() -> None:
    sentence = (
        f"Zgodnie z dokumentem „[Przewodnik - aplikacja mobilna]({PDF_URL})” "
        "kartę można czasowo zablokować."
    )

    reply = _ask([sentence], [GUIDE_HIT], [0], query="Jak zablokować kartę?")

    assert reply.knowledge_answer is not None
    assert "rejected" not in reply.knowledge_answer
    # PII nie rusza linku: UUID nie zamienia się w „[telefon]”.
    assert PDF_URL in reply.sentences[0]
    assert "[telefon]" not in reply.sentences[0]


def test_invented_number_next_to_source_link_is_still_rejected() -> None:
    sentence = f"Zgodnie z „[Przewodnik]({PDF_URL})” blokada kosztuje 25 zł."

    reply = _ask([sentence], [GUIDE_HIT], [0], query="Jak zablokować kartę?")

    assert reply.knowledge_answer is not None
    assert reply.knowledge_answer["rejected"] == "ungrounded_number"


def test_model_receives_source_url_unchanged_while_question_is_still_redacted() -> None:
    url = "https://www.pkobp.pl/api/public/5ca7cf34-8582-40c3-9d65-1e3c279933d2.pdf"
    requests: list[dict[str, Any]] = []
    model = answerer({"sentences": ["Zablokujesz."], "sources": [0]}, requests)
    hit = Hit("d", "Regulamin", "Zablokuj kartę.", "Regulamin, s. 6", 1, url=url)
    model.answer(SearchResult("ok", [hit]), "mój PESEL 44051401359")
    sent = json.loads(requests[0]["messages"][1]["content"])
    assert sent["documents"][0]["source_url"] == url
    # Tokeny rozumowania nie mogą wypchnąć odpowiedzi poza limit.
    assert requests[0]["max_tokens"] >= 4096
    assert "44051401359" not in json.dumps(sent)
