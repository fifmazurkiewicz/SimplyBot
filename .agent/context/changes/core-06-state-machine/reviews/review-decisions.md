# Review decisions — core-06-state-machine (implementation-review)

Źródło: `reviews/implementation-review.md` (2026-11-29).

## REV-001 — Brak testu behawioralnego R-10 (timeout commit → get_confirmation)

- Finding: `implementation-review.md` REV-001
- Severity: medium
- Impact: plan fidelity, correctness (R-10)
- Decision: Fix now
- Owner: implementer
- Rationale: Kod ścieżki uncertain istnieje, ale `docs/testing-strategy.md` wymaga integracji dla R-10.
- Status: done
- Follow-up: `test_commit_timeout_queries_confirmation_once_without_retry`
- Evidence: 52 pytest green; evidence.md
- Re-evaluation trigger: n/a

## REV-002 — Roadmap CORE-06 Done przed zamknięciem review

- Finding: `implementation-review.md` REV-002
- Severity: medium
- Impact: plan fidelity, operations
- Decision: Fix now
- Owner: implementer
- Rationale: najpierw In progress; Done dopiero po zamknięciu findingów.
- Status: done
- Follow-up: roadmap → Done po approve
- Evidence: `docs/roadmap.md` + kanban
- Re-evaluation trigger: n/a

## REV-003 — Moduł flows/ i testy niecommitowane (untracked)

- Finding: `implementation-review.md` REV-003
- Severity: medium
- Impact: operations (merge, CI)
- Decision: Fix now
- Owner: implementer
- Rationale: commit + push na `feat/s1-persona-flow`
- Status: done
- Follow-up: commit w tej sesji
- Evidence: git log / status po push
- Re-evaluation trigger: n/a

## REV-004 — Brak testu integracji run_turn + continue_flow

- Finding: `implementation-review.md` REV-004
- Severity: low
- Impact: correctness (styk turns ↔ engine)
- Decision: Fix now
- Owner: implementer
- Rationale: `test_run_turn_continues_active_block_card_flow_without_knowledge`
- Status: done
- Follow-up: dodany test w `test_bot_core_turns.py`
- Evidence: 52 pytest green
- Re-evaluation trigger: n/a
