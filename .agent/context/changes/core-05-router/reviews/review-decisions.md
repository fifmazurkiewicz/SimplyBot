# Review decisions — core-05-router

Źródło: `reviews/independent-review.md` (follow-up 2026-11-29).

Dyspozycja koordynatora: REV-01 i REV-02 Fix now (czerwone testy);
REV-03…REV-08 Fix now (małe); VR-02 → REV-05. **Zaakceptowane przez koordynatora.**

## REV-01 — aktywnego flow nie da się przerwać ani porzucić

- Finding: `independent-review.md` REV-01
- Severity: blocker
- Impact: user / correctness (ADR 0001 §4 — zmiana tematu anuluje, bez commit)
- Decision: Fix now
- Owner: implementer (worktree cursor)
- Rationale: brak jawnej ścieżki anulowania blokuje UX i narusza kontrakt potwierdzeń
- Status: verified
- Follow-up: `flows/abandon.py` + `engine.continue_flow`; test `test_active_flow_abandon_topic_change_closes_without_commit`
- Evidence: `evidence.md` § follow-up REV-01…08

## REV-02 — do KnowledgeClient trafia surowy tekst

- Finding: `independent-review.md` REV-02
- Severity: blocker
- Impact: security/privacy (D-79, ADR 0001 §3)
- Decision: Fix now
- Owner: implementer
- Rationale: Ragger loguje pełne zapytanie; tylko `search_query` po redakcji PII
- Status: verified
- Follow-up: `turns._safe_search_query` + `redact_for_search`; brak query → `clarify_search`
- Evidence: `test_knowledge_without_search_query_clarifies_without_search`, `test_knowledge_search_query_is_pii_redacted`

## REV-03 — selecting_card ignoruje anuluj

- Finding: `independent-review.md` REV-03
- Severity: minor
- Decision: Fix now
- Status: verified
- Evidence: `test_active_flow_anuluj_in_selecting_card_closes_without_commit`

## REV-04 — pusty search_query woła KnowledgeClient

- Finding: `independent-review.md` REV-04
- Severity: minor
- Decision: Fix now
- Status: verified
- Evidence: wspólna ścieżka z REV-02 (`_safe_search_query`)

## REV-05 — VR-02 stan flow po wyjątku continue_flow

- Finding: `independent-review.md` REV-05; `core-06…/implementation-review-verification-close.md` VR-02
- Severity: minor
- Decision: Fix now
- Status: verified
- Evidence: `router.continue_active_flow` → `store.clear`; `test_run_turn_continue_flow_exception_returns_technical_without_classify`

## REV-06 — redakcja PII dla `/search`

- Finding: `independent-review.md` REV-06
- Severity: minor
- Decision: Fix now
- Status: verified
- Evidence: `persona.masking.redact_for_search` (PAN/IBAN/email/telefon/PESEL)

## REV-07 — po anulowaniu kolejna tura → classify/knowledge

- Finding: `independent-review.md` REV-07
- Severity: minor
- Decision: Fix now
- Status: verified
- Evidence: druga faza `test_active_flow_abandon_topic_change_closes_without_commit`

## REV-08 — dryf kontekstu zmiany

- Finding: `independent-review.md` REV-08
- Severity: minor
- Decision: Fix now
- Status: verified
- Evidence: ten plik + `progress.md` + `evidence.md` zaktualizowane w tym samym commitcie

## Prior IND-*

- IND-01: verified (technical_problem + clear store w REV-05)
- IND-02: done (`progress.md`)

## VER-U-1 — testy abandon bez asercji braku commit

- Finding: `verification.md` U-1
- Severity: low
- Impact: correctness / regression (cancel + commit przeszłoby testy)
- Decision: Fix now
- Owner: implementer (worktree cursor)
- Rationale: wrapper `RecordingBank` + `assert "commit" not in phases` w testach without_commit
- Status: verified
- Follow-up: `test_router_turns.RecordingBank`; testy abandon + frazy U-3
- Evidence: `evidence.md` § verification close; deliberate break commit-on-abandon → RED

## VER-U-2 — redakcja PII bez imion/adresów

- Finding: `verification.md` U-2
- Severity: low
- Impact: privacy (imiona/adresy idą do Raggera; poza zakresem REV-06 / D-79 na PAN/IBAN/email/telefon/PESEL)
- Decision: Skip
- Owner: koordynator (upoważnienie właściciela)
- Rationale: zgodne z ADR/REV-06; rozszerzenie redakcji imion/adresów nie jest w zakresie S1 CORE-05
- Status: accepted
- Follow-up: brak w CORE-05
- Evidence: `verification.md` U-2; sonda verifiera
- Re-evaluation trigger: decyzja właściciela rozszerzająca D-79 / CORE-10 o dane osobowe wprost, albo wyciek imienia/adresu w logach Raggera

## VER-U-3 — luki heurystyki wants_abandon

- Finding: `verification.md` U-3
- Severity: low
- Impact: user (utknięcie w pętli dopytania zgody; bez commit)
- Decision: Fix now
- Owner: implementer
- Rationale: dodać frazy „nie chcę zastrzegać”, „wróć do menu”, „cofnij”, „zapomnij” z testami bez commit; klasyfikator LLM → CORE-02
- Status: verified
- Follow-up: `flows/abandon.py` + `test_active_flow_abandon_phrases_close_without_commit`
- Evidence: 4 parametryzowane testy; `"commit" not in bank.phases`
