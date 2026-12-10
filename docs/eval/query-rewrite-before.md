# H4 / EVAL-03 — raport harnessu (before)

Przebiegi: **1**, scenariusze: 14, tury: 22. Wygenerowano: 2026-12-10 03:46.
Oczekiwania wg D-106 (id 2, 3, 7 = dopytanie). main b26fe8a, safe_query

| Metryka | Wartość |
|---|---|
| Task success (scenariusz zaliczony = wszystkie tury) | 57% |
| Trafność intencji (tury z oczekiwaną intencją) | 86% |
| Zbędne wywołania Raggera | 3 |
| Brakujące wywołania Raggera | 0 |
| Latencja tury p50 / p95 (ms, z bot-core) | 4655 / 9804 |
| Latencja ścienna p50 / p95 (ms, klient) | 4663 / 9816 |
| Koszt / tura (szacunek) | 0 USD |

szacunek: 0.0004 USD/klasyfikacja, +0.0008 USD/odpowiedź z wiedzy (ceny założone, nie zmierzone — API nie zwraca kosztu tury).

| id | scenariusz | zaliczone | naruszenia |
|---|---|---|---|
| 1 | TOiPA #1 | 1/1 | — |
| 2 | TOiPA #2 | 1/1 | — |
| 3 | TOiPA #3 | 0/1 | ragger: zbędne wywołanie |
| 4 | TOiPA #4 | 1/1 | — |
| 5 | TOiPA #5 | 0/1 | direction: oczekiwano abstain, jest clarify |
| 6 | TOiPA #6 | 1/1 | — |
| 7 | TOiPA #7 | 0/1 | ragger: zbędne wywołanie |
| 8 | TOiPA #8 | 0/1 | direction: oczekiwano answer, jest clarify |
| 9 | TOiPA #9 | 1/1 | — |
| 10 | TOiPA #10 | 1/1 | — |
| M1 | Dopytanie → odpowiedź na dopytanie | 0/1 | direction: oczekiwano answer, jest abstain; ragger: zbędne wywołanie |
| M2 | Zmiana produktu w trakcie (jawna wzmianka nadpisuje) | 1/1 | — |
| M3 | Wtrącenia aha/ok/dzięki w trakcie dopytania | 0/1 | intent: oczekiwano ['thanks'], jest fees_question |
| M6 | Przelew BLIK w Koncie za Zero i dopytanie „sam blik” (regresja BLIK) | 1/1 | — |
