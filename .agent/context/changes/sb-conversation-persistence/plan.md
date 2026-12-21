# SB conversation persistence — plan

## Cel i kryteria akceptacji

1. Dodać konfigurację ścieżki SQLite i 30-dniowej retencji rozmów.
2. Zastąpić RAM-only store trwałym SQLite bez zmiany publicznego API modelu/store.
3. Utrwalać każdą mutację tur, Debug, metadanych i nagrania oraz odtwarzać ją po restarcie.
4. Zachować limity 1000 rozmów, 200 linii i 8 MiB audio oraz usuwanie admina.
5. Uruchamiać purge na starcie i przez dotychczasowe punkty okresowe/lazy.
6. Pokryć restart store/aplikacji, listę admina i retencję testami behawioralnymi.
7. Zaktualizować `.env.example`, instalację, API, retencję, strategię testów i D-122.
8. Dodać i zwalidować diagram przepływu trwałych danych.

## Zadania

- [x] T1 — konfiguracja, schema SQLite i serializacja JSON/BLOB.
- [x] T2 — trwałe mutacje, FIFO, delete i retencja.
- [x] T3 — wiring aplikacji i testy restart/retencja/admin list.
- [ ] T4 — dokumentacja, D-122 i diagram Archify.
- [ ] T5 — pytest, ruff, mypy, review, poprawki i pełna weryfikacja.

## Review focus

- Uszkodzony JSON nie może prowadzić do wykonania kodu ani ujawnienia innego rekordu.
- Bezpośrednie zmiany `Conversation` i `StoredTurn` muszą zostać zapisane.
- Restart musi zachować surowe bytes audio i media type bez konwersji.
- FIFO i retencja muszą usuwać rekord także z dysku, nie tylko cache.
- Sekwencyjny restart aplikacji z tą samą bazą musi pokazać tę samą listę admina;
  runtime pozostaje kontraktem jednego workera z cache obiektów.

## Weryfikacja

- `uv run pytest services/bot-core/tests/test_conversation_persistence.py services/bot-core/tests/test_ops02_retention.py services/bot-core/tests/test_admin_conversations.py -q`
- `uv run pytest`
- `uv run ruff check .`
- `uv run ruff format --check .`
- `uv run mypy services`
- Archify `finalize ... --repo-root ... --quality showcase --json`.
