# Frame — debug-tab

## Problem

Admin nie widzi w jednym miejscu, co bot-core zrobił w turze (prompty, klasyfikacja, Ragger, akcje bankowe, powód odpowiedzi). „JSON Raggera” w czacie pokazuje tylko fragment odpowiedzi wiedzy.

## Affected

- Admin UI (nowa zakładka Debug)
- bot-core (zapis śladu tury + endpoint admin)
- Operatorzy demo / diagnoza regresji dialogu i wiedzy

## Constraints

- Track B nietknięty
- Ślad czyta stan dialogu (w tym pending clarification po #211), nie zmienia logiki
- Ta sama polityka PII co widok rozmów (D-83/D-93); sekrety maskowane; retencja = rozmowy; bez wysyłki na zewnątrz
- Koordynacja z #209 (timeout wiedzy) i #211 (kontekst dialogu); D-103/D-104 zajęte → D-105

## Success

Admin otwiera Debug, wybiera rozmowę (domyślnie bieżącą), rozwija turę i sekcje, kopiuje JSON; nie-admin dostaje 403; testy pytest + Vitest + a11y jak reszta UI.
