# G1 — macierz wyników: SimplyBot (Track A)

Wyniki dla scenariuszy z [toipa-g1-scenarios.md](toipa-g1-scenarios.md) na żywym
czacie SimplyBot (`BOT_CORE_KNOWLEDGE_CLIENT=http`, Ragger grupa `simplybot`).

**Status (2026-12-01): przebieg live 1..5 jeszcze nie wykonany.** Agent nie ma
dostępu do lokalnych poświadczeń admina (`.env`), więc nie wpisano wyników —
żadna komórka poniżej nie jest zgadywana. Uzupełnia osoba z lokalnym `.env`;
6..10 dopełniają kolejne przebiegi (Cursor/Codex).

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
| 6 | — | — | — | do uzupełnienia (Cursor/Codex) |
| 7 | — | — | — | do uzupełnienia (Cursor/Codex) |
| 8 | — | — | — | do uzupełnienia (Cursor/Codex) |
| 9 | — | — | — | do uzupełnienia (Cursor/Codex) |
| 10 | — | — | — | do uzupełnienia (Cursor/Codex) |
