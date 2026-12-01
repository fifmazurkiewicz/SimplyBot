# G1 — macierz wyników: SimplyBot (Track A)

Wyniki dla scenariuszy z [toipa-g1-scenarios.md](toipa-g1-scenarios.md) na żywym
czacie SimplyBot (`BOT_CORE_KNOWLEDGE_CLIENT=http`, Ragger grupa `simplybot`).

**Status (2026-12-01):** id **6..10** potwierdzone ponownie harnessem
`scripts/toipa_g1_run.py` → bot-core `:8080` (surowy zrzut:
[toipa-g1-matrix-simplybot-live-6-10.json](toipa-g1-matrix-simplybot-live-6-10.json)).
Wcześniejszy przebieg UI (`:5174`) dawał te same kierunki błędu. id **1..5**
nadal „nie uruchomiono”.

## Jak uruchomić

Wymaga działającego Raggera i bot-core (zob. [../demo-ragger.md](../demo-ragger.md)).
Poświadczenia tylko ze środowiska, skrypt ich nie wypisuje:

```bash
set -a; . ./.env; set +a
uv run python scripts/toipa_g1_run.py 6 7 8 9 10 --out /tmp/toipa-g1-results.json
```

Każde `id` to osobna, nowa rozmowa (bez kontekstu poprzednich pytań).

## Kryteria

- `wynik` — zgodność z `oczekiwany_kierunek`: `ok` / `częściowo` / `błąd`.
- `cytaty?` — `tak`, gdy `final.citations` niepuste.
- `halucynacja?` — `tak`, gdy w odpowiedzi jest liczba lub fakt nieobecny
  w cytowanych fragmentach (F2: kwoty tylko z cytatów).
- `notatka` — krótko: co bot odpowiedział / dopytał, ewentualna przyczyna błędu.

## Macierz

| id | wynik | cytaty? | halucynacja? | notatka |
|---|---|---|---|---|
| 1 | nie uruchomiono | — | — | oczekiwane `answer` |
| 2 | nie uruchomiono | — | — | oczekiwane `answer` |
| 3 | nie uruchomiono | — | — | oczekiwane `answer` |
| 4 | nie uruchomiono | — | — | oczekiwane `clarify` |
| 5 | nie uruchomiono | — | — | oczekiwane `abstain` |
| 6 | błąd | tak | nie | harness: Junior 15 zł + Dziecko 0/15 zł (wizerunek) zamiast `clarify` rodzaju karty; `clarification_needed=false`; Źródła(2) |
| 7 | błąd | tak | nie | harness: opłaty roczne Platinum/Infinite zamiast prowizji przewalutowania; Źródła(3) |
| 8 | błąd | tak | nie | harness: przelewy wewnętrzne/SEPA/SORBNET, bez Express Elixir; Źródła(1) |
| 9 | błąd | tak | nie | harness: „prowadzenie rachunku oszczędnościowego 0 zł” zamiast `clarify` przyczyny; Źródła(1) |
| 10 | błąd | tak | nie | harness: to samo 0 zł rachunek oszczędnościowy zamiast `clarify` rodzaju konta; Źródła(1) |
