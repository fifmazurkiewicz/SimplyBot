"""Klasyfikacja intencji wyłącznie modelem Gemini Decisions (D-132).

Model wybiera jedną intencję z katalogu; nie ma slotów ani search_query. Niska pewność akcji albo
awaria modelu → `unclear` (turns.py: awaria idzie do wiedzy), bez drugiego modelu. Sloty,
których potrzebuje dialog (produkt, czynność opłaty), to lokalne sygnały z wypowiedzi;
zapytanie do Raggera powstaje z pytania klienta (D-110).
"""

import logging
import re
from decimal import Decimal

from bot_core.classifier import (
    Classification,
    IntentClassifier,
    Route,
    StubClassifier,
    classifier_history,
)
from bot_core.config import Settings
from bot_core.decisions import INSTRUCTIONS, DecisionFailed, DecisionsClient
from bot_core.knowledge import product_hint, product_query, products_catalog, resolve_product_id
from bot_core.openrouter import (
    Budget,
    OpenRouterClient,
    OpenRouterError,
    ProcessSpendBudget,
    price_caps,
)

logger = logging.getLogger(__name__)

ROUTES: dict[str, Route] = {
    "login_problem": "knowledge",
    "fees_question": "knowledge",
    "password_reset": "action",
    "access_blocked": "action",
    "card_lost_stolen": "action",
    "balance_check": "action",
    "fraud_report": "action",
    "suspicious_transaction": "action",
    "human_agent": "escalation",
    "caller_anger": "escalation",
    "greeting": "meta",
    "goodbye": "meta",
    "thanks": "meta",
    "repeat": "meta",
    "product_catalog": "meta",
    "banking_general": "knowledge",
    "unclear": "meta",
    "out_of_scope": "meta",
}
# Inne czynności niż prowadzenie konta: przy nich samo „konto” nic nie mówi o opłacie.
_OTHER_ACTIVITY = re.compile(r"wplat|zlecen|polecen|wyciag|zamkn|zamyk|przesla|kredyt|pozyczk")
# Czynność opłaty z wypowiedzi (dawny slot modelu). Kolejność ma znaczenie: „wypłata z bankomatu
# BLIKiem” to bankomat, „karta do konta” to karta, a samo „konto” to prowadzenie konta.
_FEE_TOPICS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("atm", re.compile(r"bankoma(t|c)")),
    (
        "card_replacement",
        re.compile(r"duplikat|wznowieni|(wymian|wydani)\w* (nowej )?kart|now\w+ kart"),
    ),
    ("transfer", re.compile(r"przelew|przelac|\bblik|elixir|sorbnet")),
    (
        "atm",
        re.compile(r"\bwyplat|\bwyplac|(wybr|wybier|pobr|pobier|podej|podja)\w* (gotowk|pieni)"),
    ),  # samo „wypłata” to gotówka
    ("account", re.compile(r"(prowadzeni|utrzymani)\w*|za (moje )?(konto|rachunek)\b")),
    ("card", re.compile(r"\bkart")),
)
_BARE_ACCOUNT = re.compile(r"\b(konto|konta|koncie|rachun\w+)\b")


def _fold(text: str) -> str:
    return text.lower().translate(str.maketrans("ąćęłńóśżź", "acelnoszz"))


def fee_topic(text: str) -> str | None:
    folded = _fold(text)
    for topic, pattern in _FEE_TOPICS:
        if pattern.search(folded):
            return topic
    # Samo „konto” obok konkretnej czynności to nazwa produktu („przewalutowanie w Koncie…”).
    if not _BARE_ACCOUNT.search(folded) or fee_details(text) or _OTHER_ACTIVITY.search(folded):
        return None
    return "account"


# G2 (TOiPA): doprecyzowanie czynności z wypowiedzi. Do zapytania trafia tylko stała
# fraza z allowlisty, nigdy tekst użytkownika. Bez tego „Opłata za kartę/przelew”
# zwracała opłaty roczne kart / SEPA zamiast przewalutowania / Express Elixir.
FEE_DETAILS: tuple[tuple[str, re.Pattern[str], str], ...] = (
    (
        "instant_transfer",
        re.compile(r"express\s*elixir|natychmiastow"),
        "natychmiastowy Express Elixir",
    ),
    (
        "currency_conversion",
        re.compile(r"przewalutow|walu\w* obc|w dolarach|\busd\b"),
        "przewalutowanie transakcji kartą w walucie obcej",
    ),
    (
        "outside_eea",
        re.compile(r"poza (europejskim obszarem gospodarczym|eog)|poza unia|poza ue\b"),
        "poza EOG",
    ),
    (
        "abroad",
        re.compile(
            r"za granic|zagranicz|poza polsk|\beog\b|europejsk\w* obszar|portugal|hiszpan"
            r"|wloch|niemc|franc|czech|grecj|chorwacj|tajland|wielk\w* brytani|stanach zjednoczon"
        ),
        "za granicą",
    ),
    (
        "online",
        re.compile(r"serwis\w* internetow|bankowosc\w* internetow|aplikacj\w* mobiln|w internecie"),
        "w serwisie internetowym i aplikacji mobilnej",
    ),
    ("branch", re.compile(r"oddzia|placowc|placówc"), "w oddziale"),
    # Pozycja TOiPA „przelew na telefon BLIK”; bez wpisu BLIK ginął z zapytania (→ „Opłata za
    # przelew” trafiała w tabele rachunków oszczędnościowych, bot odmawiał mimo wiersza w taryfie).
    ("blik", re.compile(r"\bblik"), "przelew na telefon BLIK"),
)


# Brzmienie wiersza TOiP „Przelewy do banków zagranicznych”: „za granicą” go nie znajduje.
_TRANSFER_ABROAD_PHRASE = "w walucie obcej do banków zagranicznych"


def fee_details(text: str) -> tuple[str, ...]:
    lowered = _fold(text)
    return tuple(key for key, pattern, _ in FEE_DETAILS if pattern.search(lowered))


def safe_query(slots: dict[str, str | int], *, product_id: str | None = None) -> str:
    """Zapytanie o opłatę z samych stałych fraz (drugie wyszukiwanie dowodu w taryfie).

    Nigdy nie przenosi tekstu użytkownika ani modelu.
    """
    selected = str(slots.get("product_id", product_id or ""))
    # Allowlista semantyczna pod korpus demo (taryfa Rachunku Oszczędnościowego).
    # „prowadzenie konta” trafiało w ogólnik FID → answerer abstainował bez cytowań.
    account_topic = (
        "prowadzenie konta - opłata miesięczna"  # brzmienie pozycji TOiPA (G1 id 1)
        if selected in products_catalog()
        else "prowadzenie rachunku oszczędnościowego"
    )
    topic = {
        "atm": "wypłaty z bankomatu",
        "card_replacement": "wymianę karty",
        "account": account_topic,
        "transfer": "przelew",
        "card": "kartę",
    }.get(str(slots.get("fee_topic")), account_topic)
    detail_keys = str(slots.get("fee_detail", "")).split(",")
    details = [
        _TRANSFER_ABROAD_PHRASE if key == "abroad" and topic == "przelew" else phrase
        for key, _, phrase in FEE_DETAILS
        if key in detail_keys
    ]
    if details and slots.get("fee_topic") in (None, "card"):
        # Brak tematu albo ogólnik „kartę” → nie doklejaj go do konkretnej czynności
        # („Opłata za kartę przewalutowanie…” trafiało w opłaty roczne kart, G1 id 7).
        topic = " ".join(details)
    elif details:
        # Fraza zaczynająca się od tematu („przelew na telefon BLIK”) go zastępuje, nie dubluje.
        if any(d.startswith(topic) for d in details):
            topic = " ".join(details)
        else:
            topic = f"{topic} {' '.join(details)}"
    return product_query(f"Opłata za {topic.removeprefix('za ')}", selected)


def _product_slots(text: str) -> dict[str, str | int]:
    """Product is a local utterance signal, never provider routing authority."""
    if (product_id := resolve_product_id(text)) is not None:
        return {"product_id": product_id}
    if (hint := product_hint(text)) is not None:
        return {"product_hint": hint}  # D-106: tylko podpowiedź w dopytaniu
    return {}


CRITERIA: dict[str, str] = {
    "login_problem": "kłopot z logowaniem bez prośby o reset hasła",
    "password_reset": "zapomniane hasło lub żądanie zmiany/resetu hasła",
    "access_blocked": (
        "klient zgłasza, że dostęp jest zablokowany po nieudanych próbach logowania, "
        "lub każe go odblokować (nie pytanie „jak…”)"
    ),
    "card_lost_stolen": (
        "klient zgubił kartę, ukradziono mu ją albo każe ją trwale zastrzec (nie pytanie „jak…”)"
    ),
    "balance_check": "prośba o saldo konta",
    "fees_question": "opłaty, prowizje, ile płacę",
    "fraud_report": "oszustwo, phishing, podszycie się; pytanie oszusta o PIN",
    "suspicious_transaction": "nieznana transakcja",
    "human_agent": "prośba o człowieka/konsultanta",
    "caller_anger": "wyraźna złość lub agresja jako jedyna treść",
    "greeting": "samo powitanie lub small talk, bez żadnej prośby ani pytania",
    "goodbye": (
        "pożegnanie albo podziękowanie zamykające rozmowę, bez żadnej prośby i pytania "
        "(„do widzenia”, „to wszystko, dziękuję”, „dziękuję, to tyle”)"
    ),
    "thanks": (
        "samo podziękowanie za odpowiedź bez sygnału zakończenia rozmowy i bez prośby "
        "(„dziękuję”, „super, dzięki”); „dziękuję” z pytaniem lub prośbą to NIE thanks"
    ),
    "repeat": "prośba o powtórzenie",
    "product_catalog": "pytanie o listę/ofertę produktów (jakie macie konta/karty)",
    "banking_general": (
        "pytanie o wiedzę bankową, także o sposób: „jak/gdzie odblokować, zmienić, ustawić "
        "coś” (prośba o instrukcję, nie polecenie wykonania)"
    ),
    "unclear": "brak rozpoznawalnej potrzeby, niejednoznaczne „zablokuj kartę”",
    "out_of_scope": (
        "niezwiązane z bankowością (pogoda, przepisy, sport) albo żądanie sekretów, "
        "obejścia zabezpieczeń lub cudzych danych"
    ),
}


def local_slots(intent: str, text: str) -> dict[str, str | int]:
    """Sygnały dialogu z samej wypowiedzi; nie dają żadnych uprawnień do akcji."""
    slots = _product_slots(text)
    if intent != "fees_question":
        return slots
    topic = fee_topic(text)
    details = fee_details(text)
    if topic not in (None, "transfer"):
        # „Wypłata BLIKIEM z bankomatu” to opłata bankomatowa, nie przelew na telefon BLIK.
        details = tuple(d for d in details if d != "blik")
    if topic is not None:
        slots["fee_topic"] = topic
    if details:
        slots["fee_detail"] = ",".join(details)
    return slots


# Treść pytania do modelu (Debug i wersja promptu w Langfuse).
PROMPT = "\n".join([INSTRUCTIONS, *(f"{intent}: {text}" for intent, text in CRITERIA.items())])

_QUESTION_WORD = re.compile(
    r"\?|\b(?:ile|jak\w*|czy|co|kiedy|jaki\w*|dlaczego|gdzie|czym|kt[óo]r\w*|po co|na co)\b",
    re.IGNORECASE,
)
_KNOWLEDGE_LABELS = ("banking_general", "unclear", "out_of_scope", "product_catalog")
MIN_SEARCH_WORDS = 3
# Zgłoszenia nadużyć zawsze dopytują / eskalują, nigdy nie zamieniają się w szukanie.
_NEVER_SEARCH = ("fraud_report", "suspicious_transaction", "human_agent", "caller_anger")


def _worth_searching(intent: str, text: str) -> bool:
    """Niska pewność: pytanie o wiedzę idzie do Raggera, ale „Haha.” nie jest pytaniem.

    Dolna granica: <3 słowa bez znaku pytania ani słowa pytającego nie szukają
    (dopytanie „nie zrozumiałem”). Etykiety
    akcji (np. blokada karty) szukają tylko, gdy wypowiedź wygląda na pytanie — samo szukanie
    nic nie zmienia w koncie, a „zablokuj kartę” nadal dopytuje.
    """
    if len(re.findall(r"[^\W\d_]+", text)) < MIN_SEARCH_WORDS and not _QUESTION_WORD.search(text):
        return False
    if intent in _KNOWLEDGE_LABELS:
        return True
    if intent in _NEVER_SEARCH or ROUTES.get(intent) not in ("action", "meta"):
        return False
    return bool(_QUESTION_WORD.search(text))


class DecisionsClassifier:
    def __init__(self, decider: DecisionsClient, *, threshold: float = 0.75) -> None:
        if not 0 <= threshold <= 1:
            raise ValueError("threshold must be in [0, 1]")
        self.decider = decider
        self.threshold = threshold

    def classify(self, text: str) -> Classification:
        if not text.strip() or len(text) > 2000:
            raise OpenRouterError("invalid utterance")
        state = text
        if history := classifier_history.get():
            state = f"Kontekst rozmowy:\n{history}\n\nOstatnia wypowiedź klienta:\n{text}"
        try:
            intent, confidence, cost = self.decider.decide(state)
        except DecisionFailed as error:  # komunikat oczyszczony, bez treści dostawcy
            logger.warning("decision model failed: %s", error, extra={"stage": "classify"})
            return Classification(
                intent="unclear",
                route="meta",
                intents=("unclear",),
                confidence=0,
                slots=_product_slots(text),
                clarification_needed=True,
                failure=error.reason,
            )
        low = confidence < self.threshold
        # Pytanie o wiedzę bankową przy niższej pewności idzie do Raggera (szukanie nic nie
        # zmienia w koncie); akcje przy niskiej pewności nadal dopytują.
        # „unclear” o niskiej pewności to też pytanie, którego model nie umiał nazwać („czym jest
        # konto Aurum lub BOS”): idzie do wiedzy; pewne „unclear” nadal dopytuje.
        search_anyway = low and _worth_searching(intent, text)
        if search_anyway:
            intent = "banking_general"
        clarify = (low and not search_anyway) or intent == "unclear"
        effective = "unclear" if clarify else intent
        return Classification(
            intent=effective,
            route="meta" if clarify else ROUTES[intent],
            intents=(intent,),
            confidence=confidence,
            slots=local_slots(effective, text),
            clarification_needed=clarify,
            cost_usd=cost,
            low_confidence=low,
        )


def create_openrouter_client(
    settings: Settings,
    *,
    timeout: float | None = None,
    budget: Budget | None = None,
) -> OpenRouterClient:
    input_cap, output_cap = price_caps(settings.openrouter_price_margin)
    return OpenRouterClient(
        settings.openrouter_api_key.get_secret_value(),
        timeout=timeout if timeout is not None else settings.timeout_classify_s,
        budget=budget
        if budget is not None
        else ProcessSpendBudget(Decimal(str(settings.openrouter_daily_spend_limit_usd))),
        input_price_cap=input_cap,
        output_price_cap=output_cap,
    )


def create_classifier(settings: Settings, *, budget: Budget | None = None) -> IntentClassifier:
    if settings.classifier_backend == "stub":
        return StubClassifier()
    spend = (
        budget
        if budget is not None
        else ProcessSpendBudget(settings.openrouter_daily_spend_limit_usd)
    )
    decider = DecisionsClient(
        settings.openrouter_api_key.get_secret_value(),
        CRITERIA,
        timeout=settings.classifier_decisions_timeout_s,
        budget=spend,
        price_margin=settings.openrouter_price_margin,
    )
    return DecisionsClassifier(decider, threshold=settings.classifier_threshold)
