# Implementation review — core-07-persona-flow (CORE-07)

- **Recenzent:** niezależna sesja `implementation-review` (worktree `.worktrees/cursor`), 2026-11-29. Kodu nie edytował. Drugi przebieg w tej samej sesji (bez osobnego subagenta) — ujawnione jako nie w pełni niezależny od pierwszego przejścia.
- **Baza / zakres:** branch `feat/s1-persona-flow`, HEAD `3dddd55` (MB-01). Review dotyczy **niezacommitowanego** diffu CORE-07 względem HEAD (nie całego merge-base do `main`).
- **W zakresie:** `persona/`, `bank_client/`, `routers/personas.py`, create w `routers/conversations.py`, `cli.py`, `config.py`, `main.py`, `fixtures/personas.json`, testy `test_persona_*.py` / `test_bank_client.py`, docs (`.env.example`, `api-reference.md`, `roadmap*`, `testing-strategy.md`), `pyproject.toml`/`uv.lock`.
- **Poza zakresem review:** UI wyboru persony, CORE-06 / `turns.py` wiring, klasyfikator (równoległy agent).
- **Przeczytane:** `frame.md`, `plan.md`, `decisions.md`, `evidence.md`, `progress.md`, `reviews/plan-review.md`, ADR 0001 §4–§5 (orientacyjnie), `docs/testing-strategy.md` R-04/R-06, seed MB-01, pełny diff i nowe moduły.
- **Graft:** niedostępny; orientacja przez pliki i `rg`.

## Wynik: **APPROVE** (po poprawkach REV-001…005, 2026-11-29)

Pierwszy przebieg: **REVISE**. Autor zamknął REV-001…005 (store assertion, typ `persona_id`, installation, Fake karty, token przy URL). Ponowna weryfikacja: pytest/ruff/mypy zielone; dyspozycje `verified`. Kryteria CORE-07 spełnione; `classifier.py` / `turns.py` nietknięte.

## Ustalenia

### Krytyczne / wysokie

Brak.

### Średnie

**REV-001 — Roadmap i kanban oznaczają CORE-07 jako Done przed zamknięciem implementation-review.**
`docs/roadmap.md` (status Done) i `docs/roadmap-kanban.html` (karta w Done), podczas gdy `progress.md` ma status „implementation complete → implementation-review”, a ten review dopiero powstaje. Skill: materialny mismatch plan/progress/board → wynik revise; najpierw rekordy kanoniczne, potem regeneracja tablicy.
*Wpływ:* plan fidelity; fałszywy sygnał „gotowe do archiwum/merge”.
*Poprawka:* `docs/roadmap.md` → `In progress` (albo Done dopiero po approve + dyspozycjach verified); regeneracja `docs/roadmap-kanban.html`. Zaktualizować `progress.md` po poprawkach.

**REV-002 — Test create nie sprawdza, że magazyn rozmowy dostał `persona_id`.**
`test_persona_catalog.py` asercuje tylko `response.json()["persona_id"]`. Router zwraca `persona.id` z katalogu niezależnie od tego, co faktycznie zapisał `ConversationStore.create` (`routers/conversations.py:73–80`). Regresja `store.create(..., None, ...)` przy poprawnej odpowiedzi API przejdzie testy, a CORE-06 dostanie rozmowę bez tożsamości.
*Wpływ:* correctness / R-04 izolacja persony w kolejnym przyroście.
*Poprawka:* po create odczytać `app.state.store.get(conversation_id)` (lub równoważny hook) i asercować `persona_id == "pers_lena"` / explicit id; ewentualnie zaostrzyć typ `Conversation.persona_id` do `str` (bez `None`) skoro create zawsze ustawia personę.

### Niskie

**REV-003 — `docs/installation.md` nie dokumentuje `BOT_CORE_MOCK_BANK_TOKEN`; opis URL jest mylący.**
Tabela ma `BOT_CORE_MOCK_BANK_URL` („domyślnie `http://127.0.0.1:8001`”) i samo `MOCK_BANK_TOKEN`, bez `BOT_CORE_MOCK_BANK_TOKEN`. W kodzie `Settings.mock_bank_url` default `""` (Fake); `.env.example` ma URL wypełniony i obie zmienne tokenu. AGENTS.md wymaga nowych zmiennych w setup docs.
*Poprawka:* dodać wiersz `BOT_CORE_MOCK_BANK_TOKEN` (= wartość `MOCK_BANK_TOKEN`); doprecyzować, że pusty URL → Fake, a wartość w `.env.example` to lokalny przykład.

**REV-004 — `FakeBankClient` ma karty tylko dla `pers_lena` / `pers_marek`.**
Katalog i seed MB-01 mają cztery persony (`pers_anna`, `pers_tomasz`). Lokalny smoke bez URL (Fake) dla Anny/Tomasza zwraca `not_found`, podczas gdy Http↔seed działa.
*Poprawka:* uzupełnić `_CARDS` o anna/tomasz zgodnie z seedem (albo jawny komentarz + test, że Fake celowo pokrywa tylko podzbiór używany w S1).

**REV-005 — Start z `mock_bank_url` i pustym tokenem nie jest odrzucany.**
`check_startup` nie wymaga `mock_bank_token` gdy URL jest ustawiony; `.env.example` ma URL i puste tokeny → `HttpBankClient` wyśle `Bearer ` i dostanie 401 dopiero przy pierwszym tool call.
*Poprawka:* w `check_startup` (lub walidatorze Settings) wymagać niepustego tokenu gdy URL niepusty; opcjonalnie test settings.

### Informacyjne (bez karty dyspozycji)

- **Maskowanie nie czyści PIN/CVV w wolnym tekście wartości** (np. `{"note":"PIN 9911"}` → wyciek). Plan/C-07 celują w klucze JSON + regex PAN/IBAN; mock-bank `list_cards` nie emituje takich pól. Świadome ograniczenie S1 — rozszerzenie przy CORE-06/CORE-10 jeśli tool payload może zawierać narrację.
- **`last4` jako `int` nie dostaje formatu `*XXXX`** — seed/API zwracają string; brzegowy przypadek.
- **Maskowanie i `bank_client` nie są podpięte do `TurnDeps`/`turns.py`** — zgodne z zakresem (konsument = CORE-06).
- **UI** ignoruje nowe `persona_id` w odpowiedzi create (typ TS bez pola) — poza zakresem CORE-07; dodatkowe pole JSON jest nieszkodliwe.
- Znane ostrzeżenie Starlette/httpx w TestClient — jak w `testing-strategy.md`.

## Pokrycie planu i kryteriów akceptacji

| Kryterium / focus review | Stan | Dowód |
|---|---|---|
| Default persona przy create (brak `persona_id` → nie null) | Spełnione w kodzie; test tylko odpowiedzi API | `conversations.py:73–80`, `cli.py:26–27`, `test_new_conversation_assigns_default_*`; luka store → REV-002 |
| Nieznana persona → 422 | Spełnione | `test_unknown_persona_is_rejected` |
| `GET /v1/personas` (3–5, default, bez PII) | Spełnione (4 persony = seed) | `test_list_personas_*`, `personas.json` ↔ `seed.yaml` |
| HTTP `/v1/tools/*` + Auth + `X-Conversation-Id` + `X-Persona-Id` | Spełnione | `HttpBankClient.call_tool` zawsze ustawia nagłówki; izolacja ASGI |
| Maskowanie PAN/IBAN; PIN/hasło/CVV poza promptem | Spełnione dla kluczy JSON | `test_pin_password_cvv_*`, `test_full_pan_and_iban_*`, deliberate break w `evidence.md` |
| T-integration persona A ≠ karty B | Spełnione | `test_http_bank_client_sends_persona_*` |
| Brak zmian `classifier.py` / `turns.py` | Spełnione | `cmp` względem HEAD — bajtowo identyczne |
| Docs / roadmap Task 4 | Częściowo | api-reference + `.env.example` + testing-strategy OK; roadmap Done przedwcześnie → REV-001; installation niepełne → REV-003 |

## Bezpieczeństwo i prywatność

- Katalog UI bez email/telefonu — OK (D-71).
- Sekret serwisowy przez `BOT_CORE_MOCK_BANK_TOKEN` / Bearer — OK; brak walidacji przy starcie → REV-005 (ops, nie wyciek).
- Maskowanie sekretów przed promptem obecne jako biblioteka z testami R-06 podstawy; nie jest jeszcze jedyną ścieżką runtime (CORE-06 musi wołać `tool_result_for_prompt`).
- Klient nie loguje body odpowiedzi narzędzi.
- Izolacja persony potwierdzona integracją ASGI (różne last4).

## Zgodność z konwencjami

- Moduły osobno od classifier/turns (C-02) — OK.
- Fake przy pustym URL (C-04) — OK.
- `httpx` runtime dep + `package-data` fixtures — OK.
- Minimalny styk API (create + GET personas) — OK.

## Dowody weryfikacji (ta sesja)

| Check | Result |
|---|---|
| `uv run pytest` `test_persona_catalog` + `test_persona_masking` + `test_bank_client` | 10 passed |
| `uv run pytest services/bot-core/tests/` | 40 passed, 1 znane ostrzeżenie Starlette/httpx |
| `classifier.py` / `turns.py` vs HEAD | unchanged |
| Graft | niedostępny |

Nie uruchamiano ponownie pełnego workspace pytest / ruff / mypy w tej sesji — `evidence.md` autorstwa implementacji raportuje 68 passed + ruff/mypy OK; traktowane jako twierdzenie autora, częściowo potwierdzone subsetem powyżej.

## Outcome

**REVISE** — zamknąć REV-001 i REV-002 (must-fix przed approve); REV-003…005 zalecane w tym samym przebiegu. Po poprawkach: ponowny implementation-review diffu i przeniesienie dyspozycji do `verified` z dowodem w `evidence.md`.
