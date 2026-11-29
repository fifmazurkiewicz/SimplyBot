# Review decisions

## REV-001 — Wiedza po klasyfikacji LLM
- Finding: implementation-review.md, round 1
- Severity: medium
- Impact: correctness, brak odpowiedzi/cytatu mimo dowodów
- Decision: Fix now
- Owner: codex
- Rationale: zachować działającą ścieżkę walking skeleton
- Status: verified
- Follow-up: T2, test LLM(fake transport) + domyślny FakeKnowledgeClient
- Evidence: evidence.md

## REV-002 — Powtórne płatne rekordy
- Finding: implementation-review.md, round 1
- Severity: medium
- Impact: operations, koszt i kontrakt najwyżej jednej próby
- Decision: Fix now
- Owner: codex
- Rationale: odmowa uruchomienia przy niepustym ledger jest prostsza i bezpieczniejsza od resume
- Status: verified
- Follow-up: T3, guard przed pierwszą klasyfikacją, zachowanie istniejącego raportu
- Evidence: evidence.md

## REV-003 — Dokumentacja API
- Finding: implementation-review.md, round 1
- Severity: low
- Impact: convention alignment
- Decision: Fix now
- Owner: codex
- Rationale: addytywny kontrakt wymaga aktualnej dokumentacji
- Status: verified
- Follow-up: docs/api-reference.md
- Evidence: evidence.md

## REV-004 — Izolacja subprocess eval
- Finding: implementation-review.md, round 2
- Severity: medium
- Impact: correctness, tests could touch real cost history
- Decision: Fix now
- Owner: codex
- Rationale: test must never share runtime ledger or key with real evaluation
- Status: verified
- Follow-up: T3, complete evaluator/gold/docs sandbox in tmp_path
- Evidence: 49 targeted tests passed, niezależny re-review approve

## REV-005 — Lock obejmuje finalny raport
- Finding: implementation-review.md, round 2
- Severity: medium
- Impact: correctness, concurrent evaluator could overwrite checkpoint
- Decision: Fix now
- Owner: codex
- Rationale: only lock owner can write; release after final JSON/MD
- Status: verified
- Follow-up: T3, lock refusal preserves report bytes
- Evidence: red concurrency regression then green, niezależny re-review approve

## REV-006 — Dowody szczegółów diagramu
- Finding: implementation-review.md, round 4
- Severity: low
- Impact: convention alignment, provenance
- Decision: Fix now
- Owner: codex
- Rationale: call sites nie dowodzą limitu, progu ani słownika query
- Status: verified
- Follow-up: źródła router/config/llm_classifier w JSON diagramu; nowy finalize
- Evidence: evidence.md

## Independent review Claude (2026-11-29) — `reviews/independent-review-claude.md`

Dyspozycja koordynatora: REV-01…04 Fix now; minory jeśli małe. Wykonane na `feat/s1-answer` (CORE-08 Etap 3).

## IND-CLAUDE-REV-01 — redakcja PII przed OpenRouter
- Finding: independent-review-claude.md REV-01
- Severity: major
- Impact: privacy, ADR 0001 §3
- Decision: Fix now
- Owner: cursor
- Rationale: wypowiedź na wire po `redact_for_search`; hint ostatnich 4 cyfr zachowany
- Status: verified
- Follow-up: test `openrouter_redacts_pii_on_wire_preserving_last_four_hint`
- Evidence: services/bot-core/tests/test_bot_core_classifier.py

## IND-CLAUDE-REV-02 — tolerancja nadmiarowego pola
- Finding: independent-review-claude.md REV-02
- Severity: major (dostępność)
- Impact: poprawne intencje odrzucane przez zbędny slot / długi search_query
- Decision: Fix now
- Owner: cursor
- Rationale: drop znanych slotów spoza intencji; długi search_query → null; obce pola nadal forbid
- Status: verified
- Follow-up: testy access_blocked + failed_attempts przy innej intencji
- Evidence: services/bot-core/tests/test_bot_core_classifier.py

## IND-CLAUDE-REV-03 — limit wydatków online
- Finding: independent-review-claude.md REV-03
- Severity: medium
- Impact: abuse kredytu OpenRouter na `/turns`
- Decision: Fix now
- Owner: cursor
- Rationale: `ProcessSpendBudget` + `BOT_CORE_OPENROUTER_DAILY_SPEND_LIMIT_USD`; docs + R-16
- Status: verified
- Follow-up: limit kredytu w panelu OpenRouter nadal wymagany (dokumentacja)
- Evidence: test_process_spend_budget_blocks_after_limit; docs/installation.md

## IND-CLAUDE-REV-04 — cap ceny z marginesem
- Finding: independent-review-claude.md REV-04
- Severity: medium
- Impact: availability przy podwyżce cennika
- Decision: Fix now
- Owner: cursor
- Rationale: list price × `BOT_CORE_OPENROUTER_PRICE_MARGIN` (domyślnie 1.2) dla max_price i rezerwy
- Status: verified
- Follow-up: test_provider_max_price_uses_configured_margin
- Evidence: openrouter.py; .env.example

## IND-CLAUDE-REV-05 — timeout wątku / httpx
- Finding: independent-review-claude.md REV-05
- Severity: minor
- Impact: wyciek wątków przy wolnym POST
- Decision: Fix now (częściowo)
- Owner: cursor
- Rationale: `httpx.Timeout(total, connect=min(1,total))`; pełny executor/semafor → follow-up
- Status: verified (partial)
- Follow-up: ograniczony executor klasyfikatora przy obciążeniu
- Evidence: openrouter.py

## IND-CLAUDE-REV-06 — metryki n/a
- Finding: independent-review-claude.md REV-06
- Severity: minor
- Impact: raport eval
- Decision: Skip
- Owner: cursor
- Rationale: gold v1.1 ma próbki per etykieta; nie blokuje merge; trigger: nowy gold z pustymi klasami
- Status: accepted skip
- Follow-up: precision/recall None przy zerowym mianowniku
- Evidence: independent-review-claude.md

## IND-CLAUDE-REV-07 — unbilled w upper bound
- Finding: independent-review-claude.md REV-07
- Severity: minor
- Impact: dokumentacja ledger
- Decision: Skip
- Owner: cursor
- Rationale: margines vs 1 USD duży; trigger: kolejny płatny eval
- Status: accepted skip
- Follow-up: `reconciled_by` w wpisie unbilled
- Evidence: independent-review-claude.md
