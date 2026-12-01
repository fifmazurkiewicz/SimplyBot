# Implementation review

Scope: feat/eval02-llm vs merge base 823df9b (origin/main at branch creation),
CLI/caller loop/budget/tests and associated docs only. Original worktree's
uncommitted classifier/config changes are excluded. Independent reviewer:
review_eval02, read-only fresh agent; second pass after fixes.

## Findings

### REV-001 (medium) — exact-cap escalation reported failed

runner checked spent exhaustion before terminal escalation. Synthetic ASGI
SC-04 reproduced failure at settled cost 0.01 / cap 0.01. Fixed by distinguishing
unsettled costs and checking the known terminal route before spent exhaustion.
Boundary regression red then green. Independent re-review: approve, 22 tests.

### REV-002 (low) — plan telemetry wording

Isolation wording overstated existing optional Langfuse behavior. Fixed plan,
README and installation docs: Sentry disabled, Langfuse scores remain optional.
No new telemetry capability or ingest enabled by this work.

## Coverage and outcome

Approved owner contract implemented: opt-in real LLM calls, default stub,
6 existing scenarios, shared run cap, JSON/MD retained, no new dependencies,
MockTransport offline tests and real ASGI turn requests. Privacy redaction
applies before generated text reaches next turn and report. Accounts isolated
from application data; fake bank/knowledge prevent mutations of configured
services. No deployment/runtime/API change to bot-core.

Final focused eval 64 pass; lint/format/mypy/build pass. Full backend suite
before final budget-refusal latch: 538 pass, 1 explicitly live test skipped.
Refusal latch has focused red/green coverage and independent final approve
(23 focused tests passed); CI rechecks complete branch.
No live LLM quality claim or bank-state verification. Outcome: approve, subject
to PR CI; all findings verified in review-decisions.md, no accepted skips.
