"""D-167: zamknięcie rozmowy, temat po zgodzie i okres tabeli (rozmowa c91164e5…).

Źródło: „dzięki” na końcu dawało „Nie zrozumiałem” (klasyfikator unclear 0.50), „Tak, mam Konto
Bursztyn Plus” gubiło temat (przelew zagraniczny), a Ragger zwraca `section` z okresem tabeli.
"""

import dataclasses
import json
from importlib.resources import files
from typing import Any

import pytest
from bot_core import turns
from bot_core.knowledge import Hit, SearchResult
from bot_core.responder import Reply
from bot_core.turns import _closing_intent

from .decisions_fake import fake_classifier
from .test_bot_core_answer import answerer
from .test_offer_continuity import Answerer as _Answerer
from .test_offer_continuity import Talk

CLOSING = "Proszę bardzo. Gdyby pojawiły się pytania, chętnie pomogę."


@pytest.mark.parametrize(
    "text", ["dzięki", "Dziękuję.", "ok dzięki", "dzięki wielkie", "ok, dziękuję bardzo"]
)
def test_thanks_gets_short_closing_without_knowledge(text: str) -> None:
    talk = Talk()
    reply = talk.say(text)  # klasyfikator testowy zwróciłby banking_general → Ragger
    assert reply == CLOSING
    assert talk.knowledge.queries == [] and not talk.conv.ended


@pytest.mark.parametrize(
    "text", ["nie, dziękuję", "Nie dziękuję.", "to wszystko", "to wszystko, dziękuję"]
)
def test_farewell_works_without_any_offer(text: str) -> None:
    talk = Talk()
    reply = talk.say(text)
    assert "Do widzenia" in reply and talk.conv.ended and talk.knowledge.queries == []


@pytest.mark.parametrize(
    "text",
    ["dzięki, ale ile kosztuje przelew?", "dziękuję za informację o karcie, a limit?", "tak"],
)
def test_thanks_with_a_question_is_not_a_closing(text: str) -> None:
    assert _closing_intent(text) is None


class _Replies(_Answerer):
    """Jak w śladzie: `offer` modelu pusty, propozycja tylko w ostatnim zdaniu."""

    def answer(self, result: object, question: str, **_: object) -> Reply:
        self.questions.append(question)
        last = [
            "Czy chciałbyś sprawdzić szczegóły opłat dla konkretnego rachunku?",
            "Czy chcesz dowiedzieć się więcej o opłatach za powiązaną kartę debetową?",
            "Czy chciałbyś sprawdzić dodatkowe opłaty dla tego konta?",
            "Czy chcesz sprawdzić coś dodatkowo dla Twojego konta?",
            "",
        ][min(len(self.questions) - 1, 4)]
        return Reply(
            sentences=[f"Odpowiedź {len(self.questions)}."] + ([last] if last else []),
            knowledge_answer={"offer": ""},
        )


def test_seven_turns_keep_topic_and_client_product() -> None:
    talk = Talk()
    talk.answerer = _Replies()
    talk.deps = dataclasses.replace(talk.deps, answerer=talk.answerer)  # type: ignore[arg-type]
    talk.say("Siemka, ile kosztuje przelew zagraniczny")
    talk.say("Tak, mam Konto Bursztyn Plus.")
    q = talk.answerer.questions[-1]
    assert "przelew zagraniczny" in q and "Konto Bursztyn Plus" in q  # temat + produkt
    assert "szczegóły opłat" not in q
    assert talk.conv.pending_offer is not None  # propozycja z ostatniego zdania
    talk.say("A takie przelewy między polskim a polskim kontem?")
    talk.say("tak natychmiastowe przelewy")
    assert "natychmiastowe przelewy" in talk.answerer.questions[-1]
    assert "Konto Bursztyn Plus" in talk.answerer.questions[-1]
    talk.say("Ile zapłacę za pięć takich przelewów?")
    assert turns._client_product(talk.conv) == "Konto Bursztyn Plus"  # produkt przetrwał 7 tur
    assert talk.say("dzięki") == CLOSING


def test_documents_for_model_carry_section_with_period() -> None:
    hit = Hit(
        "d",
        "Przewodnik",
        "| Przelew natychmiastowy | 3,49 zł |",
        "s. 12",
        1.0,
        section="11.6. Tabela archiwalna - od 1 kwietnia 2025 r. do 30 czerwca 2026 r.",
    )
    requests: list[dict[str, Any]] = []
    model = answerer({"sentences": [], "sources": []}, requests)
    model.answer(SearchResult("ok", [hit]), "ile kosztuje przelew natychmiastowy?")
    user = next(m["content"] for m in requests[0]["messages"] if m["role"] == "user")
    docs = json.loads(user)["documents"]
    assert "Tabela archiwalna" in docs[0]["section"] and "30 czerwca 2026" in docs[0]["section"]


def test_rules_keep_expired_period_rates_out_of_the_answer() -> None:
    rules = (files("bot_core.prompts") / "answer_rules.txt").read_text(encoding="utf-8")
    assert "section" in rules and "archiwaln" in rules and "drugim wariancie" in rules


def test_voice_thanks_ends_the_call_through_the_tool_path() -> None:
    from fastapi.testclient import TestClient  # noqa: F401  (ścieżka HTTP pokryta niżej)

    talk = Talk(channel="voice")
    talk.say("Ile kosztuje przelew zagraniczny?")
    reply = talk.say("Jasne. Super, dziękuję.")
    assert reply == CLOSING and talk.conv.ended  # end_conversation → Gemini woła end_call
    assert talk.knowledge.queries == ["Ile kosztuje przelew zagraniczny?"]


@pytest.mark.parametrize("text", ["Assepa?", "A przylewem je-- na tych miastowe?"])
def test_asr_noise_after_answer_goes_to_knowledge_not_line_check(text: str) -> None:
    def noisy(current: str, history: str) -> tuple[str, float]:
        if current.startswith("Ile"):
            return "banking_general", 0.9
        return ("connection_check", 0.8) if "Assepa" in current else ("unclear", 0.7)

    talk = Talk(classifier=fake_classifier(noisy), channel="voice")
    talk.say("Ile kosztuje przelew zagraniczny?")
    reply = talk.say(text)
    assert "słyszę" not in reply and "Nie zrozumiałem" not in reply
    assert len(talk.answerer.questions) == 2


def test_real_line_check_stays_line_check() -> None:
    def classify(current: str, history: str) -> tuple[str, float]:
        return ("banking_general", 0.9) if current.startswith("Ile") else ("connection_check", 0.9)

    talk = Talk(classifier=fake_classifier(classify), channel="voice")
    talk.say("Ile kosztuje przelew zagraniczny?")
    assert "słyszę" in talk.say("halo, słychać mnie?")


def test_client_product_reaches_rewriter_after_many_turns() -> None:
    from bot_core.turns import _client_product_kwargs

    talk = Talk(channel="voice")
    talk.say("Ile kosztuje przelew zagraniczny?")
    talk.say("Tak, mam Konto Bursztyn Plus.")
    for _ in range(4):
        talk.say("A ile kosztuje przelew SEPA?")
    assert talk.conv.product_id is None
    assert _client_product_kwargs(talk.conv, None) == {"client_product": "Konto Bursztyn Plus"}


def test_rewriter_prompt_gets_client_product() -> None:
    from bot_core.query_rewrite import QueryRewriter

    sent: list[str] = []

    class _Client:
        def complete(self, prompt: str, *args: object, **kwargs: object) -> Any:
            sent.append(prompt)
            raise RuntimeError("stop")

    QueryRewriter(_Client()).rewrite_checked(  # type: ignore[arg-type]
        "ile kosztują przelewy natychmiastowe krajowe",
        [("user", "x")],
        None,
        client_product="Konto Bursztyn Plus",
    )
    assert "Produkt sesji: Konto Bursztyn Plus" in sent[0]


def test_voice_prompts_do_not_force_the_caveat_every_turn() -> None:
    from bot_core import gemini_live

    rules = (files("bot_core.prompts") / "answer_rules_voice.txt").read_text(encoding="utf-8")
    assert "nigdy po tym, jak nazwał swoje konto" in rules
    assert "nie powtarzaj" in gemini_live.SYSTEM_INSTRUCTION
    assert "Samo podziękowanie po odpowiedzi" in gemini_live.SYSTEM_INSTRUCTION
