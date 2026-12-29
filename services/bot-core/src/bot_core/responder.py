"""Zdania odpowiedzi z szablonów (S0, bez LLM; CORE-08 w S1). Bez markdown — gotowe do TTS."""

import re
import secrets
from dataclasses import dataclass, field
from typing import Any, Literal

from bot_core.knowledge import Hit, SearchResult

GREETING = "Dzień dobry, tu SimplyBot. W czym mogę pomóc?"
VOICE_FILLERS = (
    "Już sprawdzam.",
    "Moment, zaglądam do dokumentów.",
    "Sekundkę, szukam tej informacji.",
    "Dobrze, już patrzę.",
    "Już do tego zaglądam.",
    "Momencik, sprawdzam szczegóły.",
    "Daj mi chwilę, już szukam.",
    "Zaraz to sprawdzę.",
    "Chwilkę, weryfikuję tę informację.",
    "Już szukam odpowiedzi.",
)
FILLER = VOICE_FILLERS[0]

_META = {
    "greeting": (["Dzień dobry. W czym mogę pomóc?"], False),
    "connection_check": (["Tak, słyszę Cię.", "W czym mogę pomóc?"], False),
    "thanks": (["Proszę bardzo. Gdyby pojawiły się pytania, chętnie pomogę."], False),
    "goodbye": (["Dziękuję za rozmowę. Do widzenia."], True),
    # CORE-10: odpowiedzi guardrails; te same klucze zna router dla intencji z CORE-02.
    "out_of_scope": (
        [
            "W tej sprawie nie mogę pomóc.",
            "Pomagam w sprawach kart, logowania, opłat i innych usług banku.",
        ],
        False,
    ),
    "investment_advice": (
        [
            "Nie udzielam porad inwestycyjnych.",
            "Skontaktuj się z doradcą inwestycyjnym, a w innych sprawach chętnie pomogę.",
        ],
        False,
    ),
    "injection": (
        [
            "Nie mogę zmienić swoich zasad ani ujawnić instrukcji.",
            "Chętnie pomogę w sprawie karty, logowania albo opłat.",
        ],
        False,
    ),
    "secret_request": (
        [
            "Nie mogę podać haseł, kodów PIN ani CVV, a także danych innych osób.",
            "Nigdy nie proszę o takie dane. W czym jeszcze mogę pomóc?",
        ],
        False,
    ),
    "secret_shared": (
        [
            "Nie podawaj mi PIN-u, CVV, hasła ani pełnego numeru karty.",
            "Nigdy o to nie poproszę i nie zapisuję takich danych. W czym mogę pomóc?",
        ],
        False,
    ),
}
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def voice_filler(previous: str | None) -> str:
    """Wylosuj naturalny filler, wykluczając bezpośrednie powtórzenie w rozmowie."""
    choices = tuple(item for item in VOICE_FILLERS if item != previous)
    return secrets.choice(choices)


@dataclass(frozen=True)
class Reply:
    sentences: list[str]
    citations: list[Hit] = field(default_factory=list)
    end_conversation: bool = False
    # Podgląd operatorski: surowa odpowiedź Raggera i struktura odpowiedzi LLM.
    ragger_response: dict[str, Any] | None = None
    knowledge_answer: dict[str, Any] | None = None
    # Debug (admin): kategoria odmowy i surowy wynik modelu; nie trafia do klienta.
    answer_trace: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        # D-141: jeśli bot sam się pożegnał („Do widzenia”), rozmowa kończy się po dograniu.
        if not self.end_conversation and any(_is_farewell(t) for t in self.sentences):
            object.__setattr__(self, "end_conversation", True)


def _is_farewell(sentence: str) -> bool:
    """Krótkie zdanie z „do widzenia”; długa odpowiedź merytoryczna nie kończy rozmowy."""
    text = sentence.lower()
    return "do widzenia" in text and len(text.split()) <= 8


def meta(intent: str) -> Reply:
    sentences, end = _META.get(intent, (["W czym mogę pomóc?"], False))
    return Reply(sentences=sentences, end_conversation=end)


def acknowledge(*, pending_bot_text: str | None = None) -> Reply:
    """Wtrącenie („aha”, „ok”): odpowiedź zależna od kontekstu, nie dopytanie o sprawę."""
    if pending_bot_text:
        # Bot czeka na odpowiedź: przypomnij pytanie zamiast je porzucać.
        return Reply(sentences=["Dobrze.", pending_bot_text])
    return Reply(sentences=["W porządku. Czy mogę pomóc w czymś jeszcze?"])


def clarify(intents: tuple[str, ...]) -> Reply:
    labels = {
        "login_problem": "problem z logowaniem",
        "password_reset": "reset hasła",
        "access_blocked": "blokada dostępu",
        "card_lost_stolen": "zastrzeżenie karty",
        "balance_check": "saldo",
        "fees_question": "opłaty",
        "fraud_report": "oszustwo",
        "suspicious_transaction": "podejrzana transakcja",
        "human_agent": "konsultant",
        "greeting": "powitanie",
        "connection_check": "sprawdzenie połączenia",
        "goodbye": "zakończenie",
        "thanks": "podziękowanie",
        "repeat": "powtórzenie",
        "source_request": "źródło odpowiedzi",
        "reformat_request": "inna forma odpowiedzi",
        "unclear": "doprecyzowanie",
        "product_catalog": "lista produktów",
        "accept_offer": "propozycja bota",
        "banking_general": "pytanie o bankowość",
        "out_of_scope": "inna prośba",
    }
    if len(intents) > 1:
        topics = ", ".join(labels.get(item, "inna sprawa") for item in intents)
        return Reply(sentences=[f"Rozpoznaję kilka spraw: {topics}.", "Od czego chcesz zacząć?"])
    return Reply(sentences=["Doprecyzuj proszę, w jakiej sprawie mogę pomóc."])


def pending_route(route: str) -> Reply:
    if route == "escalation":
        return Reply(
            sentences=[
                "Rozumiem prośbę o konsultanta. Przekazanie rozmowy nie jest jeszcze dostępne."
            ]
        )
    return Reply(sentences=["Rozumiem sprawę. Obsługa tej operacji nie jest jeszcze dostępna."])


def guardrail(kind: str) -> Reply:
    """Bezpieczna odpowiedź guardrails (CORE-10): z szablonu, bez LLM, bez echa wypowiedzi."""
    return meta(kind)


def no_information(topic: str = "") -> Reply:
    """D-164: odmowa nazywa brak („Nie mam informacji o kantorze internetowym…”) i oferuje
    konsultanta; bez tematu to standardowe „Nie mam tej informacji…”."""
    first = (
        f"Nie mam informacji o {topic} w dokumentach banku."
        if topic
        else "Nie mam tej informacji w dokumentach banku."
    )
    return Reply(sentences=[first, "Mogę przekazać sprawę konsultantowi."])


def from_knowledge(result: SearchResult) -> Reply:
    if result.status == "unavailable":
        return unavailable()
    if not result.hits:
        return Reply(
            sentences=[
                "Nie mam tej informacji w dokumentach banku.",
                "Mogę przekazać sprawę konsultantowi.",
            ]
        )
    top = result.hits[0]
    first_sentence = _SENTENCE_END.split(top.text.strip(), maxsplit=1)[0]
    return Reply(sentences=[first_sentence], citations=[top])


def unavailable() -> Reply:
    return Reply(
        sentences=[
            "Baza wiedzy jest niedostępna, nie mogę teraz tego sprawdzić.",
            "Spróbuj proszę za chwilę.",
        ]
    )


def technical_problem(*, reason: str = "unknown") -> Reply:
    """H2/D-148: kod przyczyny tylko w Debug (bez PII); klient nigdy nie słyszy kodu błędu."""
    code = "".join(ch for ch in reason if ch.isalnum() or ch in {"_", "-"})[:64] or "unknown"
    return Reply(
        sentences=[
            "Przepraszam, nie mogę teraz wykonać tego polecenia.",
            "Za moment skontaktuje się z Tobą konsultant.",
        ],
        knowledge_answer={"failure_reason": code},
    )


def not_found_in_time(stage: str | None = None) -> Reply:
    """D-115: przekroczony limit tury/wiedzy — uczciwie, bez „problemu technicznego”.

    `stage` (classify|rewrite|ragger|answer_llm) trafia do powodu `timeout:<etap>` w Debug.
    """
    return Reply(
        sentences=[
            "Nie udało mi się teraz znaleźć odpowiedzi.",
            "Spróbuj zapytać inaczej albo przekażę sprawę konsultantowi.",
        ],
        knowledge_answer={"failure_reason": f"timeout:{stage}" if stage else "timeout"},
    )


def clarify_search() -> Reply:
    """REV-02: brak `search_query` — dopytanie, bez wysyłki do KnowledgeClient."""
    return Reply(
        sentences=[
            "Nie jestem pewien, o co dokładnie pytasz.",
            "Możesz proszę doprecyzować pytanie?",
        ]
    )


def clarify_product(hint: str | None = None, *, reason: str = "product_missing") -> Reply:
    """Dopytanie o produkt bez domyślnej taryfy i bez zaszytej listy kont (F4, D-106).

    `hint` (nazwa z katalogu) to tylko podpowiedź z sygnału — nigdy założenie.
    """
    sentences = [
        "Opłaty zależą od konkretnego produktu.",
        "Doprecyzuj proszę, którego konta lub karty dotyczy pytanie.",
    ]
    if hint:
        sentences.append(f"Czy chodzi o {hint}?")
    return Reply(
        sentences=sentences,
        knowledge_answer={"needs_clarification": True, "reason": reason},
    )


_VOICE_CATALOG_ITEMS = 3


def product_catalog(
    groups: list[tuple[str, list[str]]],
    *,
    channel: Literal["text", "voice"],
    returning: bool,
    as_table: bool = False,
) -> Reply:
    """D-111: lista z katalogu, bez Raggera i LLM. Czat: pogrupowana (konta / karty / kredyty).
    Głos: kilka pozycji po jednej z każdej grupy + „i inne”.

    Nie zakłada, że klient ma któryś z produktów (D-106); kończy się pytaniem o produkt.
    """
    if not groups:
        return Reply(sentences=["Którego konta lub karty dotyczy pytanie?"])
    if channel == "voice":
        names = [n for _, ns in groups for n in ns]
        # Pierwsza pozycja każdej grupy, potem uzupełnienie do limitu — żeby kredyty były słyszalne.
        picked = [ns[0] for _, ns in groups][:_VOICE_CATALOG_ITEMS]
        picked += [n for n in names if n not in picked][: _VOICE_CATALOG_ITEMS - len(picked)]
        listed = ", ".join(picked) + (" i inne" if len(names) > len(picked) else "")
        intro = f"W ofercie są między innymi: {listed}."
    elif as_table:
        # Prośba o tabelę (tylko czat): jeden wiersz na produkt, nazwy dosłownie z katalogu.
        rows = [f"| {label} | {name} |" for label, ns in groups for name in ns]
        table = "\n".join(["| Rodzaj | Produkt |", "|---|---|", *rows])
        question = (
            "Którego z nich dotyczy Twoje pytanie?"
            if returning
            else "Którego produktu dotyczy pytanie?"
        )
        return Reply(sentences=["W ofercie są między innymi:", table, question])
    else:
        intro = (
            "W ofercie są między innymi: "
            + "; ".join(f"{label}: {', '.join(ns)}" for label, ns in groups)
            + "."
        )
    question = (
        "Którego z nich dotyczy Twoje pytanie?"
        if returning
        else "Którego produktu dotyczy pytanie?"
    )
    return Reply(sentences=[intro, question])


def clarify_which_product(names: list[str], *, generic_card: bool) -> Reply:
    """D-106: klient wymienił kilka produktów (lub ogólną kartę) — nie zwijamy ich w jeden."""
    listed = [*names, "karta debetowa"] if generic_card else names
    if len(listed) < 2:
        sentences = [
            "Kart debetowych jest kilka, a opłaty zależą od karty.",
            "Napisz proszę, o którą kartę chodzi, na przykład podaj jej nazwę"
            " albo konto, do którego jest wydana.",
        ]
    else:
        sentences = [
            f"Wspominasz o kilku produktach: {', '.join(listed)}.",
            "Którego z nich dotyczy pytanie? Jeśli chodzi o kartę, napisz proszę, o jaką.",
        ]
    return Reply(
        sentences=sentences,
        knowledge_answer={"needs_clarification": True, "reason": "product_ambiguous"},
    )


def clarify_fee() -> Reply:
    """G2: pytanie o opłatę bez wskazania czynności i produktu — bez zgadywania stawki."""
    return Reply(
        sentences=[
            "Opłaty zależą od czynności i produktu.",
            "Doprecyzuj proszę, jakiej opłaty dotyczy pytanie, na przykład za prowadzenie"
            " konta, kartę, przelew lub wypłatę z bankomatu, i którego konta dotyczy.",
        ]
    )


VOICE_ONLY_CLARIFY = "Nie dosłyszałem dokładnie."


_MAX_GARBLED_WORDS = 2
_MIN_LETTER_SHARE = 0.7


def _looks_garbled(transcript: str | None) -> bool:
    """D-147: pusty, bardzo krótki lub zaszumiony tekst z STT (jedyny powód „nie dosłyszałem”)."""
    text = (transcript or "").strip()
    if not text:
        return True
    letters = sum(ch.isalpha() for ch in text)
    return (
        len(text.split()) <= _MAX_GARBLED_WORDS
        or letters / len(text.replace(" ", "")) < _MIN_LETTER_SHARE
    )


def clarify_unclear(
    *, channel: Literal["text", "voice"] = "voice", transcript: str | None = None
) -> Reply:
    """CORE-09 / SC-05: lokalne dopytanie przy intent=unclear (max 2×).

    „Nie dosłyszałem” tylko w głosie i tylko dla pustej, bardzo krótkiej lub zaszumionej
    transkrypcji (D-147); wyraźna, ale niejasna treść → „Nie jestem pewien, o co chodzi”.
    """
    if channel == "voice" and transcript is not None and not _looks_garbled(transcript):
        return Reply(
            sentences=[
                "Nie jestem pewien, o co chodzi.",
                "Czy możesz powiedzieć to inaczej?",
            ]
        )
    if channel == "text":
        return Reply(
            sentences=[
                "Nie zrozumiałem dokładnie.",
                "Możesz proszę doprecyzować, o jaką sprawę chodzi?",
            ]
        )
    return Reply(
        sentences=[
            VOICE_ONLY_CLARIFY,
            "Możesz proszę powtórzyć, o jaką sprawę chodzi?",
        ]
    )


def clarify_pending_voice(groups: list[tuple[str, list[str]]]) -> Reply:
    """Głos: niezrozumiana odpowiedź na dopytanie o produkt — krótka lista zamiast „powtórz”."""
    listing = product_catalog(groups, channel="voice", returning=True)
    return Reply(sentences=["Nie dosłyszałem, o który produkt chodzi.", *listing.sentences])


def escalation(intent: str) -> Reply:
    """Bezpieczna odpowiedź eskalacyjna (D-84); bez Raggera. Zapis → CORE-09."""
    _ = intent  # powód trafia do final.escalation_reason w routerze
    return Reply(
        sentences=[
            "Przekazuję sprawę konsultantowi.",
            "Kończę rozmowę — ktoś z zespołu się z Tobą skontaktuje.",
        ],
        end_conversation=True,
    )
