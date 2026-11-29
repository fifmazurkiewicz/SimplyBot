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
