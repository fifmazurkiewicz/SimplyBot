# Review decisions — core-05-router

Źródło: `reviews/independent-review.md` (2026-11-29).

## IND-01 — wyjątek continue_flow → classify

- Severity: low
- Decision: Fix now
- Owner: CORE-06 follow-up (verification close)
- Status: verified
- Evidence: `router.continue_active_flow` → log + `technical_problem`; test `test_run_turn_continue_flow_exception_returns_technical_without_classify`
- Re-evaluation trigger: n/a

## IND-02 — progress.md status

- Severity: low
- Decision: Fix now
- Status: done
- Evidence: `progress.md` → done

## Self implementation-review

- Outcome: APPROVE (potwierdzone independent APPROVE)
- Non-informational blockers: none
