# G1 — macierz wyników: SimplyBot (Track A)

Wyniki dla scenariuszy z [toipa-g1-scenarios.md](toipa-g1-scenarios.md) na żywym
czacie SimplyBot (`BOT_CORE_KNOWLEDGE_CLIENT=http`, Ragger grupa `simplybot`).

**Status (2026-12-01):** id **6..10** uzupełnione z żywego UI czatu (`:5174` → bot-core
`:8080`). id **1..5** nadal „nie uruchomiono” (przebieg Claude / osobny follow-up).

## Jak uruchomić

Wymaga działającego Raggera i bot-core (zob. [../demo-ragger.md](../demo-ragger.md)).
Poświadczenia tylko ze środowiska, skrypt ich nie wypisuje:

```bash
set -a; . ./.env; set +a
uv run python scripts/toipa_g1_run.py 1 2 3 4 5 --out /tmp/toipa-g1-results.json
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
| 6 | błąd | tak | nie | UI: kwoty Junior/Dziecko/zmiana wizerunku zamiast `clarify` rodzaju karty; Źródła(3) |
| 7 | błąd | tak | nie | UI: opłaty roczne Platinum/Infinite zamiast prowizji przewalutowania; Źródła(3) |
| 8 | błąd | tak | nie | UI: SEPA/SORBNET/wewnętrzne, bez Express Elixir; dopytanie o konto na końcu; Źródła(3) |
| 9 | błąd | tak | nie | UI: „prowadzenie rachunku oszczędnościowego 0 zł” zamiast `clarify` przyczyny; Źródła(1) |
| 10 | błąd | tak | nie | UI: to samo 0 zł rachunek oszczędnościowy zamiast `clarify` rodzaju konta; Źródła(1) |
