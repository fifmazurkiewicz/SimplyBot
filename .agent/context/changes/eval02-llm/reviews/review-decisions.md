# Review decisions

## REV-001 — exact-budget escalation

- Finding: implementation-review.md#rev-001-medium--exact-cap-escalation-reported-failed
- Severity: medium
- Impact: correctness — valid scenario incorrectly fails
- Decision: Fix now
- Owner: implementation agent
- Rationale: known terminal result must survive exact settled spend cap
- Status: verified
- Follow-up: ../progress.md
- Evidence: ../evidence.md; valid_escalation_at_exact_budget_limit_is_pass red/green; independent approve

## REV-002 — telemetry wording

- Finding: implementation-review.md#rev-002-low--plan-telemetry-wording
- Severity: low
- Impact: plan fidelity
- Decision: Fix now
- Owner: implementation agent
- Rationale: preserve existing optional Langfuse score support, accurately document it
- Status: verified
- Follow-up: ../plan.md
- Evidence: plan.md, eval/simulator/README.md and docs/installation.md corrected; independent approve
