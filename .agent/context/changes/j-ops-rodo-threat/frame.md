# Frame — OPS-02 RODO/retencja + OPS-01 threat model

## Observed problem

1. Rozmowy, ślady Debug, nagrania głosu i eskalacje żyją w pamięci procesu bez polityki czasowej (D-72: bez retencji). Brak eksportu i usuwania na żądanie admina oraz jasnej minimalizacji danych.
2. Brak jednego dokumentu threat model (STRIDE) spiętego z testami abuse dla ścieżek głos/czat/Ragger/mock-bank.

## Affected

Admin (RODO), operatorzy demo, przyszły deploy; rozmówcy (fikcyjne dane MVP); bot-core, mock-bank, UI admin.

## Constraints

- Faza J: nie ruszać CORE-17, API-05; nie przywracać usuniętego dual-provider.
- Magazyn rozmów in-memory (bez migracji SQLite w tym zakresie).
- Decyzja właściciela o okresach: propozycja + pytanie (nie zgadywać finalnych dni).
- Soft time budgets; płatne ≤ 0,20 USD; ewaluacje pełne = właściciel.
- D-106: produkt zawsze dopytywany.

## Success criteria

- OPS-02: konfigurowalna retencja, auto-purge, eksport i usunięcie (admin), docs minimalizacji, testy (wygasanie, kaskada, eksport bez cudzych danych), pytanie w `open-questions.md`.
- OPS-01: `docs/threat-model.md` (STRIDE + scenariusze) + ≥3 testy abuse dla kluczowych zagrożeń.
- Roadmap/kanban/vision D-108; PR bez merge.

## Assumptions

- Propozycja: transkrypt/Debug/eskalacje 90 dni, nagrania 30 dni, logi procesu ephemeryczne (redakcja już jest).
- Do odpowiedzi na Q-56 obowiązuje D-108 (prowizoryczna polityka z env).

## Competing explanations

N/A — zakres z kart OPS-01/02; D-72 świadomie otwierane ponownie.
