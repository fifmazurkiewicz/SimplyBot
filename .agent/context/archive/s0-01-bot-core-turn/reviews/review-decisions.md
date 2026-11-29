# Review decisions — s0-01-bot-core-turn (implementation review, 2026-11-29)

Źródło: `implementation-review.md`. Dyspozycje są propozycjami recenzenta i czekają na decyzję
autora lub właściciela. Kanban pominięty na polecenie koordynatora.

## REV-001 — Wyszukiwanie wiedzy nie jest anulowane po zamknięciu strumienia

- Finding: `implementation-review.md#średnie` (REV-001), `services/bot-core/src/bot_core/turns.py:47-56`
- Severity: medium
- Impact: correctness, operations (osierocone zadania; w S4 żądania do Raggera)
- Decision: Fix now
- Owner: autor zmiany (bot-core)
- Rationale: potwierdzone eksperymentem `leak.py`; tania poprawka `try/finally: work.cancel()`
- Status: verified
- Follow-up: —
- Evidence: `turns.py` finally → `work.cancel()`; `test_abandoned_turn_stops_the_knowledge_search`; mutacja (bez cancel) → czerwony

## REV-002 — Wyjątek poza klientem wiedzy daje pusty strumień bez `final`

- Finding: `implementation-review.md#średnie` (REV-002), `turns.py:38-67`
- Severity: medium
- Impact: correctness, kontrakt dla UI i voice gateway (R-11, R-13)
- Decision: Fix now
- Owner: autor zmiany (bot-core)
- Rationale: potwierdzone `midstream.py` (200, body puste); reguła „`final` zawsze” z planu
- Status: verified
- Follow-up: —
- Evidence: `run_turn` łapie `Exception` → `technical_problem` + `final`; `test_unexpected_turn_error_still_ends_with_apology_and_final`; mutacja → czerwony

## REV-003 — Nieużywany zapis transkryptu w pamięci

- Finding: `implementation-review.md#niskie` (REV-003), `conversations.py:12-24`, `turns.py:41,59`
- Severity: low
- Impact: privacy (ograniczenie celu), pamięć
- Decision: Fix now
- Owner: autor zmiany
- Rationale: pole tylko zapisywane, nigdzie nieczytane; historia wraca w CORE-12 razem z redakcją PII
- Status: verified
- Follow-up: —
- Evidence: usunięte `Turn` i `Conversation.turns` (bez treści wypowiedzi w pamięci)

## REV-004 — Stub klasyfikatora połyka krótkie pytania i dopasowuje fragmenty słów

- Finding: `implementation-review.md#niskie` (REV-004), `classifier.py:38-44`
- Severity: low
- Impact: correctness (pytanie trafia do `meta` bez odpowiedzi)
- Decision: Fix now
- Owner: autor zmiany
- Rationale: potwierdzone w CLI („Cześć, karta?”, „Halogeny” → powitanie)
- Status: verified
- Follow-up: —
- Evidence: dopasowanie po całych słowach + lista słów grzecznościowych; `test_meta_needs_a_whole_greeting_word_and_nothing_substantive`

## REV-005 — Testy i CLI zależą od lokalnego `.env`; CLI importuje `main`

- Finding: `implementation-review.md#niskie` (REV-005), `cli.py:12,17`, `test_bot_core_cli.py:15,34`, `test_bot_core_settings.py:24`
- Severity: low
- Impact: stabilność testów na maszynach deweloperów
- Decision: Fix now
- Owner: autor zmiany
- Rationale: łamie regułę `_env_file=None` z `testing-strategy.md`; import CLI ma efekt uboczny `create_app()`
- Status: verified
- Follow-up: —
- Evidence: `check_startup` w `config.py`, `cli.main(settings, ...)`; testy procesów z `cwd=tmp_path` i bez `BOT_CORE_*`

## REV-006 — Rozjazdy dokumentacji z ustaleniami plan-review

- Finding: `implementation-review.md#niskie` (REV-006), `.env.example:7`, `docs/installation.md:51,53,59`, `docs/api-reference.md:35`
- Severity: low
- Impact: plan fidelity, dokumentacja dla UI i gatewaya
- Decision: Fix now
- Owner: autor zmiany
- Rationale: PR-03, PR-06b, PR-11, PR-15 i PR-17 miały dyspozycję Fix now, a w docs nie są domknięte
- Status: verified
- Follow-up: —
- Evidence: `.env.example`, `installation.md`, `api-reference.md`: local+test, tymczasowy `intent`, kwoty do odczytu w S1, luka Sentry, `legacy/`, timeouty S0 vs S1

## REV-007 — Brak testu timeoutu pierwszego zdania; sprzeczny budżet dopuszczalny

- Finding: `implementation-review.md#niskie` (REV-007), `turns.py:51-56`, `config.py:18-20`
- Severity: low
- Impact: correctness (ścieżka ADR §5 `generate` bez testu)
- Decision: Fix now
- Owner: autor zmiany
- Rationale: gałąź `technical_problem()` nie ma pokrycia, a w S1 stanie się realna
- Status: verified
- Follow-up: —
- Evidence: `test_reply_that_misses_first_sentence_budget_is_a_technical_apology`; walidator `filler_after_s < timeout_first_sentence_s` + test

## REV-008 — Kształt `final` po błędzie klasyfikacji nieopisany w api-reference

- Finding: `implementation-review.md#runda-2` (REV-008), `turns.py:21`, `docs/api-reference.md:35-40`
- Severity: low
- Impact: kontrakt dla UI i voice gateway (dokumentacja)
- Decision: Fix now
- Owner: autor zmiany
- Rationale: `FALLBACK` daje `final` z `intent="unclassified"` i `route="meta"`, a api-reference wiąże `unclassified` z `knowledge`
- Status: verified
- Follow-up: —
- Evidence: zdanie w `api-reference.md` + asercja `route == "meta"` w `test_unexpected_turn_error_...`
