# Evidence

## Wykonane kontrole

- `uv run pytest services/bot-core/tests/test_conversation_persistence.py -q` — 3 passed.
- `uv run pytest services/bot-core/tests -q` — 714 passed, 1 skipped (live Ragger),
  2 znane ostrzeżenia.
- `uv run ruff check` dla zmienionych plików — passed.
- `uv run mypy` dla magazynu i testu trwałości — passed.
- Po poprawkach review: `uv run pytest -q` — 979 passed, 2 skipped (live Ragger i
  płatny ElevenLabs smoke), 30 subtests; 2 znane ostrzeżenia.
- `uv run ruff check .` i `uv run ruff format --check .` — passed, 551 plików formatted.
- `uv run mypy services` — passed, 169 plików źródłowych.
- `git diff --check` — passed.
- Po merge aktualnego `origin/main`: `uv run pytest -q` — 997 passed, 2 skipped,
  30 subtests; `ruff` passed (553 pliki), `mypy services` passed (171 plików),
  `uv build --all-packages` passed, `git diff --check` passed.
- Archify dataflow: `validate`, `deliver`, strict `check` i `browser-check` — passed;
  perceptual visual review nie był wymagany i nie był wykonywany.
- Graft został odbudowany po merge: 2771 nodes / 7391 edges; cache git-ignored.

## Tabela regresji

| Test | Zachowanie | Regresja | Zmiana, która wywoła FAIL |
|---|---|---|---|
| `test_store_restart_preserves_text_voice_debug_and_recording` | dwa kanały, stan dialogu, Debug i bytes audio przeżywają restart store | częściowy lub nietrwały snapshot | brak zapisu pola/tury/BLOB albo błędna deserializacja |
| `test_application_restart_keeps_conversation_in_admin_list` | nowa aplikacja pokazuje rozmowę i Debug adminowi | aplikacja wraca do RAM-only | brak wiring ścieżki DB albo zapisu tur |
| `test_application_startup_removes_conversation_older_than_retention` | startup usuwa rekord starszy niż 30 dni | purge działa wyłącznie po żądaniu | brak startup purge lub użycie złej zmiennej |
| `test_mutation_after_delete_cannot_restore_conversation` | stara referencja nie wskrzesza rozmowy | naruszenie delete/RODO przez callback | brak detach lub identity guard |
| `test_periodic_retention_removes_expired_conversation_without_request` | TTL działa w bezczynnym procesie | dane pozostają po TTL do następnego requestu | brak zadania lifespan |
| `test_live_transcript_is_redacted_before_sqlite_and_survives_restart` | Live zapisuje tylko zredagowany tekst | trwały PESEL/PAN w SQLite | pominięcie `redact` przed zapisem |

## Pozostałe kroki

- push, PR i obserwacja GitHub Actions.
