# Dowody

## Stan początkowy

- Baza: `origin/main` przy tworzeniu worktree, commit `a1ce1be`.
- Ragger `main`: `6db1dddfb40403aae88911239aa3c80e5173a97a`, kontrakt `2.0.0`.
- Graft: wymagane sprawdzenie uruchomione, binarka zakończyła się `Permission denied`.

## Weryfikacja

- Czerwony test: `VoiceSettingsPanel.test.tsx` — trzy nowe przypadki nie przechodziły
  przed zmianą (`401` wylogowywał, brak pola ręcznego).
- Kontrakt: `diff -q` względem `Ragger/main:docs/api/search.openapi.yaml` — identyczny.
- Guard: `test_rag04_contract_2_removes_legacy_decision_fields` — wersja 2.0.0,
  brak `drex_rejected`, `Stages.drex`, `SearchTrace.drex`/`drex_skipped`.
- `uv run ruff check .` — pass.
- `uv run ruff format --check .` — 565 plików sformatowanych.
- `uv run mypy` — pass, 205 plików źródłowych.
- `uv run pytest` — 1041 passed, 2 skipped (live Ragger i płatny TTS smoke),
  2 istniejące ostrzeżenia.
- `npx biome ci .` — pass z 6 istniejącymi ostrzeżeniami.
- `npm test` — 202 passed; po ostatnim teście auth ukierunkowany plik: 10 passed.
- `npm run build` — pass.
- Playwright `a11y.e2e.ts`, porty 28082/25174, z wymuszonym `401` gatewaya:
  5 passed.

## Tabela regresji

| Test | Zachowanie | Regresja | Zmiana, która go psuje |
|---|---|---|---|
| Vitest 401/403/502 listy | lokalny komunikat, ręczne ID, brak logout | gateway wylogowuje użytkownika lub blokuje formularz | ponowne wywołanie `onSessionExpired` w `VoiceControls` albo usunięcie fallbacku |
| Vitest 401 bot-core | autorytatywny 401 wygasza sesję | złagodzenie wszystkich 401 | usunięcie callbacku w ładowaniu profili/ustawień bot-core |
| Playwright 360 px + 401 | Ustawienia pozostają zalogowane i dostępne na mobile | logout lub overflow/mały cel dotyku | globalna obsługa 401 gatewaya albo niedostępny input |
| Guard OpenAPI 2.0 | starych pól decyzji nie ma w pinie | cofnięcie do kontraktu 1.x | przywrócenie `drex*` lub zmiana wersji |
| pytest Debug | nowe pola decyzji są prezentowane | utrata czasu/odrzuconych kandydatów | zła normalizacja `gemini_decisions*` |

## Ograniczenia

- E2E użył zainstalowanego Google Chrome, bo cache Playwright nie miał wersji 1.66.1.
- Graft pozostał niedostępny (`Permission denied`).

