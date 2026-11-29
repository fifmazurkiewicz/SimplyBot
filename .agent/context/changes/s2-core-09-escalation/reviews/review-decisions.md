# Review decisions — s2-core-09-escalation (implementation-review)

Źródło: `reviews/implementation-review.md` (2026-11-29). Re-pass po Fix now.

## REV-001 — GET /v1/escalations bez guarda env + brak T-get-escalations-dev

- Decision: Fix now → **done**
- Status: verified
- Evidence: guard `environment in (local, test)` w `routers/escalations.py`; `test_get_escalations_only_in_dev_environments`; potwierdzone re-review 2026-11-29

## REV-002 — Fail-open eskalacji gdy escalation_store is None

- Decision: Fix now → **done**
- Status: verified
- Evidence: `TurnDeps.escalation_store` wymagany; polityka zawsze w `run_turn` (bez `if store is not None`); potwierdzone re-review 2026-11-29

## REV-003 — Roadmap CORE-09 Done przed approve

- Decision: Fix now → **done**
- Status: verified
- Evidence: status In progress podczas Fix now; Done po re-APPROVE; potwierdzone re-review 2026-11-29

## REV-004 — Luki pokrycia testów

- Decision: Fix now → **done**
- Status: verified
- Evidence: `test_suspicious_transaction_escalates_without_bank`; telefon + `human_agent` reason w PII test; potwierdzone re-review 2026-11-29

## REV-005 — Docstring routera

- Decision: Fix now → **done**
- Status: verified
- Evidence: komentarz CORE-09 hard interrupt w `router.py`; potwierdzone re-review 2026-11-29
