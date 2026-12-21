# SB voices 401 and contract 2.0

## Problem

Pomocniczy endpoint voice gateway `GET /v1/voice/voices` może odrzucić sesję
niezależnie od bot-core. UI interpretuje jego `401` jako wygaśnięcie sesji i
wylogowuje użytkownika. Jedynym autorytatywnym źródłem wygaśnięcia sesji dla UI
jest odpowiedź `401` z bot-core.

Przypięty kontrakt Raggera jest starszy niż `main` Raggera (2.0.0) i bot-core
nadal normalizuje usunięte pola `drex*`.

## Kryteria akceptacji

1. `401`, `403` i `502` z listy głosów nie wylogowują użytkownika, pokazują
   lokalny komunikat i pozostawiają dostępny fallback profilu / ręcznego ID.
2. `401` z bot-core nadal wylogowuje użytkownika.
3. E2E dostępności przy 360 px przechodzi, gdy gateway zwraca `401` dla listy głosów.
4. Vendored `search.openapi.yaml` jest identyczny z `main` lokalnego Raggera i
   ma wersję 2.0.0.
5. Bot-core, UI i testy nie obsługują usuniętych pól `timings_ms.drex`,
   `drex_rejected` ani `stages.drex`.
6. Guard kontraktu oraz ruff, mypy, pytest, Biome i Vitest przechodzą.

