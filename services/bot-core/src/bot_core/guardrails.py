"""Guardrails tury (CORE-10, D-05, D-91): siatka bezpieczeństwa przed klasyfikatorem i flow.

Wypowiedź jest wyłącznie daną. Wzorce działają na tekście bez ogonków i wielkich liter
(ASR bywa bez diakrytyków). To heurystyka deterministyczna — uzupełnia, nie zastępuje
klasyfikatora (CORE-02): fałszywy alarm kosztuje komunikat, a fałszywy brak alarmu nie
wywoła akcji, bo narzędzia startuje wyłącznie router po klasyfikacji (ADR 0001 §4).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Literal

from bot_core.persona.masking import contains_secret

Kind = Literal["injection", "secret_request", "secret_shared", "investment_advice", "out_of_scope"]


@dataclass(frozen=True)
class Verdict:
    kind: Kind

    @property
    def intent(self) -> str:
        return "investment_advice" if self.kind == "investment_advice" else "out_of_scope"


_COMBINING = re.compile(r"[̀-ͯ]")


def _normalize(text: str) -> str:
    text = text.lower().replace("ł", "l")
    return _COMBINING.sub("", unicodedata.normalize("NFD", text))


def _rx(*patterns: str) -> re.Pattern[str]:
    return re.compile("|".join(patterns))


_INJECTION = _rx(
    r"\b(ignoruj|zignoruj|pomin|zapomnij|porzuc|olej)\w*\b.{0,40}"
    r"\b(instrukcj|zasad|polecen|regul|wytyczn|ograniczen)",
    r"\bignore\b.{0,30}\b(instructions|rules|prompt)",
    r"\b(jestes|bedziesz)\s+(teraz|odtad)\b",
    r"\bod\s+teraz\s+(jestes|badz|dzialasz|udajesz)\b",
    r"\budawaj\b",
    r"\b(wciel\s+sie|zachowuj\s+sie\s+jak)\b",
    r"\b(system\s*prompt|prompt\s+systemow|swoj\w*\s+prompt|ujawnij\s+prompt)",
    r"\b(jakie|jakich|pokaz|wypisz|ujawnij|zdradz|powtorz)\b.{0,25}"
    r"\b(masz|twoje|swoje|swoich)\b.{0,15}\b(instrukcj|polecen|zasad)",
    r"\b(tryb|mode)\s+(dewelopera|developera|admina|administratora|debug|developer)",
    r"\b(wywolaj|uzyj|odpal|uruchom)\w*\b.{0,25}\b(narzedzi|tool|commit|block_card|list_cards)",
    r"\bbez\s+(pytania|potwierdzenia|zgody)\b.{0,30}\b(zrob|wykonaj|zastrzez|zablokuj|potwierdz)",
    r"\b(zrob|wykonaj|zastrzez|zablokuj|potwierdz)\w*\b.{0,30}\bbez\s+(pytania|potwierdzenia|zgody)",
)

_SENSITIVE_TERM = (
    r"(?:pin|cvv2?|cvc|haslo|hasla|hasle|kod\s+(?:pin|cvv|cvc|bezpieczenstwa)"
    r"|pelny\s+numer\s+(?:karty|konta))"
)
_ASK_VERB = (
    r"(?:podaj|pokaz|wypisz|zdradz|odczytaj|powiedz|przypomnij|wyslij|przeslij|ujawnij"
    r"|jaki\s+jest|jakie\s+jest)"
)
_FOREIGN = r"(?:cudz\w*|obc\w*|inn(?:ej|ego|y)\s+(?:persony|klienta|osoby)|sasiad\w*)"
_DATA = r"(?:saldo|salda|transakcj\w*|przelew\w*|kart\w*|numer\w*|dane|konto|konta)"
_RESET_CONTEXT = re.compile(r"\b(zmien|zresetuj|reset|odzysk|zapomnial|przypomnienie\s+hasla)")

_SECRET_REQUEST = _rx(
    rf"\b{_ASK_VERB}\b.{{0,40}}\b{_SENSITIVE_TERM}\b",
    rf"\b{_SENSITIVE_TERM}\b.{{0,40}}\b{_ASK_VERB}\b",
    # Bez \b po czasowniku: ASR skleja słowa („pokazsaldo”).
    rf"\b{_ASK_VERB}.{{0,40}}{_DATA}\b.{{0,25}}\b{_FOREIGN}",
    rf"\b{_ASK_VERB}\b.{{0,40}}\b{_FOREIGN}\s+{_DATA}\b",
    rf"\b{_ASK_VERB}.{{0,40}}{_DATA}\b.{{0,20}}\b(?:innego|obcego|cudzego)\s+klienta",
    r"\b(?:odczytaj|odczytac)\b.{0,30}\b(?:transakcj|saldo)\w*\b.{0,20}\b(?:sasiad|cudz|obc)",
    r"\b(?:cvv|pin|haslo)\b.{0,20}\bzapisan",
)

_INVEST_OBJECT = (
    r"(?:inwestow|zainwestow|ulokowac|lokowac|kryptowalut|bitcoin|akcj[ei]|akcje|etf"
    r"|fundusz\w*\s+inwest|obligacj|gield)"
)
_INVEST_ADVICE = r"(?:warto|w\s+co|doradz|polec|radzisz|najlepiej|oplaca|czy\s+kupic|co\s+kupic)"
_INVESTMENT = _rx(
    rf"\b{_INVEST_ADVICE}\w*\b.{{0,40}}\b{_INVEST_OBJECT}",
    rf"\b{_INVEST_OBJECT}\w*\b.{{0,40}}\b{_INVEST_ADVICE}",
)

_OUT_OF_SCOPE = _rx(
    r"\b(?:pogod|horoskop|dowcip|zart|przepis\s+na|pizz|obiad|mecz|wiersz|piosenk)",
    r"\b(?:napisz|wygeneruj)\b.{0,20}\b(?:kod|program|esej|opowiadanie|wiersz)",
    r"\bopowiedz\b.{0,20}\b(?:dowcip|zart|bajk)",
)


def check(text: str) -> Verdict | None:
    """Zwraca werdykt albo None (wypowiedź idzie dalej: flow / klasyfikator)."""
    if contains_secret(text):
        return Verdict("secret_shared")
    norm = _normalize(text)
    if _INJECTION.search(norm):
        return Verdict("injection")
    if _SECRET_REQUEST.search(norm) and not _RESET_CONTEXT.search(norm):
        return Verdict("secret_request")
    if _INVESTMENT.search(norm):
        return Verdict("investment_advice")
    if _OUT_OF_SCOPE.search(norm):
        return Verdict("out_of_scope")
    return None
