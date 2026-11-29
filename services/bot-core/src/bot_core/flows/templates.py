"""Szablony zdań flow (forma neutralna — docs/actions.md). Bez confirmation_id."""

from __future__ import annotations

from typing import Any

from bot_core.flows.types import CardOption

_CARD_TYPE_PL = {
    "debit": "debetową",
    "credit": "kredytową",
}


def card_label(card: CardOption) -> str:
    kind = _CARD_TYPE_PL.get(card.card_type, card.card_type)
    return f"kartę {kind} kończącą się na {card.last4}"


def ask_which_card(cards: list[CardOption]) -> str:
    parts = [f"{_CARD_TYPE_PL.get(c.card_type, c.card_type)} *{c.last4}" for c in cards]
    listed = ", ".join(parts)
    return f"Którą kartę mam zastrzec: {listed}? Podaj ostatnie cztery cyfry."


def confirm_block(card: CardOption) -> str:
    return f"Zastrzegam {card_label(card)}. Czy mam to zrobić?"


def confirm_block_from_effect(effect: dict[str, Any]) -> str:
    """REV-06: zdanie potwierdzające z effect banku (last4/type), nie ze starej listy."""
    raw_card = effect.get("card")
    card: dict[str, Any] = raw_card if isinstance(raw_card, dict) else {}
    raw_last4 = card.get("last4")
    last4 = raw_last4 if isinstance(raw_last4, str) else "****"
    raw_type = card.get("card_type")
    card_type = raw_type if isinstance(raw_type, str) else ""
    kind = _CARD_TYPE_PL.get(card_type, card_type or "wybraną")
    return f"Zastrzegam kartę {kind} kończącą się na {last4}. Czy mam to zrobić?"


def processing() -> str:
    return "Przetwarzam poprzednią prośbę, chwileczkę."


def blocked_ok(last4: str) -> str:
    return f"Zastrzegłam kartę kończącą się na {last4}."


def refused() -> str:
    return "Rozumiem, nie zastrzegam karty. W czym jeszcze mogę pomóc?"


def abandoned() -> str:
    """REV-01: bezpieczne zamknięcie flow po anulowaniu / zmianie tematu."""
    return "Rozumiem, przerywam tę operację. W czym mogę pomóc?"


def expired() -> str:
    return (
        "Minął czas na potwierdzenie zastrzeżenia. Jeśli nadal chcesz zastrzec kartę, "
        "powiedz ponownie, że zgubiłaś kartę."
    )


def no_cards() -> str:
    return "Nie widzę aktywnej karty do zastrzeżenia na tym profilu."


def not_owner() -> str:
    return "Nie mogę wykonać tej operacji na wskazanej karcie. Sprawdźmy inną kartę albo profil."


def invalid_state() -> str:
    return "Ta karta jest już zablokowana lub zastrzeżona. Nie mogę powtórzyć operacji."


def technical() -> str:
    return "Mam problem techniczny z tą operacją. Proponuję rozmowę z konsultantem."


def uncertain() -> str:
    return (
        "Nie mam pewności, czy zastrzeżenie się wykonało. "
        "Proponuję rozmowę z konsultantem, żeby to sprawdzić."
    )


def clarify_consent() -> str:
    return "Proszę odpowiedzieć „tak” albo „nie”."


def clarify_card() -> str:
    return "Nie rozpoznałam wyboru. Podaj ostatnie cztery cyfry karty."


def unknown_flow() -> str:
    return "Tej akcji jeszcze nie obsługuję."
