# Independent implementation review — CORE-06 verification close

- **Data:** 2026-11-29
- **Reviewer:** niezależna sesja (subagent implementacji), tylko odczyt kodu + lokalne testy; bez edycji kodu produkcyjnego
- **Zakres:** worktree `/Users/Filip/dev/SimplyBot/.worktrees/cursor`, branch `feat/s1-persona-flow`, baza diffu `acd2fd6` (niezacommitowane zmiany + brak commitów po bazie)
- **Kontekst:** domknięcie luk z `reviews/verification.md` (stan sprzed close)
- **Porównanie:** `git diff acd2fd6`; pliki produkcyjne: `masking.py`, `store.py`, `router.py`, `bank_client/client.py`; testy: `test_persona_masking.py`, `test_flows_block_card.py`, `test_flow_state_store.py`, `test_bot_core_turns.py`

## Dowody uruchomienia (ta sesja)

| Komenda | Wynik |
|---|---|
| `uv run pytest -q` | **143 passed**, 23 subtests |
| `uv run ruff check .` | OK |
| `uv run mypy` | Success, 59 plików |
| Sonda maskowania (`PIN to 9911`, `kod cvv jest 123`) | `[ukryte]`, cyfry nie w promptcie |

Deklaracja autora (143 passed) **potwierdzona** w tym worktree.

## Werdykt: **APPROVE**

Wszystkie osiem kryteriów akceptacji domknięcia są spełnione w kodzie i testach. Jedna uwaga procesowa (niżej) nie cofa implementacji.

## Kryteria akceptacji

| # | Kryterium | Ocena | Dowód |
|---|---|---|---|
| 1 | Maskowanie wariantów `PIN to 9911` / `kod cvv jest 123` | **Spełnione** | `masking.py` `_FREE_SECRET` (wypełniacze + `kod\s+cvv`); `test_free_text_secret_variants_with_fillers_are_scrubbed` |
| 2 | Test `confirmation_expired` przy żywym lokalnym TTL | **Spełnione** | `test_bank_side_confirmation_expired_blocks_commit` (bank `confirmation_ttl_s=0.05`, engine 300 s); karta `active` |
| 3 | `not_owner` przez publiczne `continue_flow` | **Spełnione** | `test_not_owner_prepare_via_public_continue_flow`; `invalid_state` też przez `continue_flow` |
| 4 | Wyjątek `continue_flow` → log + odpowiedź techniczna, bez classify | **Spełnione** | `router.continue_active_flow` zwraca `technical_problem` + `route=meta`; `turns.run_turn` kończy na `_emit` bez `classifier`; test `test_run_turn_continue_flow_exception_returns_technical_without_classify` (`knowledge.queries == []`) |
| 5 | `FlowStateStore` + `time.monotonic` + wygasanie | **Spełnione** | `store.py` `_expire` na `get`/`put`; `FakeBankClient` injectable `clock`; `test_flow_state_store_expires_stale_entries_with_monotonic_clock` |
| 6 | Wyścig: audyt commitów, bez sprzecznych odpowiedzi | **Spełnione** | `test_parallel_tak_and_nie_yield_one_consistent_outcome`: `assert not (blocked and refused)`, `commits_ok` 0 lub 1 |
| 7 | R-10 przez `httpx.ReadTimeout` po udanym commicie | **Spełnione** | `_CommitThenReadTimeoutTransport` + `test_commit_read_timeout_after_bank_success_reconciles_via_get` (1 commit w audycie, status `blocked`) |
| 8 | Dyspozycje partial → verified; `verification.md` do commita | **Spełnione z zastrzeżeniem procesowym** | `review-decisions.md` IND-REV-04…08 ze statusem `verified` i odwołaniem do testów; `evidence.md` zaktualizowane; plik `verification.md` **istnieje jako untracked** — historyczny audyt sprzed close (treść nie zaktualizowana o addendum domknięcia) |

## Ustalenia

### VR-01 — info — `verification.md` bez addendum po close

**Problem.** `reviews/verification.md` opisuje luki **sprzed** tego follow-upu (m.in. brak `PIN to…`, partial IND-REV). Plik jest dodany do drzewa (`??`), ale treść nie odzwierciedla domknięcia; `review-decisions.md` już tak.

**Wpływ.** Niski — ryzyko mylącej dokumentacji przy archiwizacji.

**Poprawka.** Przed commitem: króki addendum na końcu `verification.md` (data, mapowanie luk → testy z tego diffu) albo osobny akapit w `evidence.md` wskazujący, że `verification.md` to snapshot pre-close.

### VR-02 — minor — Aktywny flow po wyjątku w `continue_flow`

**Problem.** Po `continue_active_flow` z wyjątkiem stan w `FlowStateStore` pozostaje (np. `awaiting_confirmation`). Kolejne tury nadal wchodzą w flow, a nie w classify — powtarzalna odpowiedź techniczna.

**Wpływ.** Niski dla S1; nie narusza kryterium 4 (brak fallthrough do knowledge).

**Poprawka (opcjonalna, CORE-09 / hardening).** Po wyjątku: `store.clear(conversation_id)` albo faza `failed`; test behawioralny drugiej tury.

### VR-03 — info — Zmiany poza zakresem CORE-06 w tym samym diffie

W diffie `acd2fd6` są też duże aktualizacje `core-05-router/reviews/independent-review.md` i drobne roadmap/kanban. Nie oceniałem ich merytorycznie jako część verification close CORE-06.

## Poprawność i bezpieczeństwo (skrót)

- **Maskowanie:** regex defense-in-depth na allowlisted `mode`; wymagane warianty przetestowane. Wariant `mój pin to 9911` maskuje sekret (`mój [ukryte]`); akceptowalne.
- **R-10 / idempotencja:** Osobne testy dla sleep-timeout (`_CommitThenLoseResponseBank`) i `httpx.ReadTimeout` — dobre pokrycie ścieżek `ToolCallError`.
- **Wyścig:** Asercje na audycie banku wzmacniają regresję względem wcześniejszego `<= 1`.
- **Sekrety w logach:** `logger.exception` w routerze bez treści użytkownika w `extra` — OK.

## Ograniczenia weryfikacji

- Graft MCP niedostępny w sesji; orientacja przez diff i `rg`.
- Nie uruchamiano CI na GitHubie ani Gitleaks w chmurze.
- Review nie jest drugą fizyczną sesją — zgodnie ze skilliem: jawna druga pass w tej samej roli reviewer.

## Zalecenie dla autora

**APPROVE** — commit verification close (w tym `verification.md` i nowy `test_flow_state_store.py`), potem push/CI PR według planu w `progress.md`.