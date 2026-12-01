# EVAL-02 — approved minimal completion

Owner approved 2026-12-01: opt-in LLM, default offline stub, SC-01…06,
MockTransport only in tests/CI, existing JSON/MD reports, no merge.
Reuse LLMCaller, OpenRouterClient, ASGI runner; no new dependencies or interfaces.
The existing caller already generates structured moves; complete its CLI wiring
and guard all LLM calls (classifier, answerer, caller) with one run budget.
Isolate accounts and fake bank/knowledge from local application configuration.
Retain verified=false: caller goal declaration is not bank-state verification.
No live quality claim without a separately authorized paid run.

## Failure scenarios and expected behavior

| Scenario | Impact | Likelihood | Source | Check |
|---|---|---|---|---|
| Default command spends credit unexpectedly | high | medium | owner opt-in; R-15/16 | CLI subprocess without flag stays stub, even with synthetic key |
| Bot answer bypasses run cap; uncertain request is followed by another charge | high | medium | R-15/16; current main.py creates separate budget | MockTransport runner, cost boundary, failed/missing usage blocks later requests |
| Generated turns are ignored or malformed reply crashes run | medium | medium | EVAL-02, SC-01…06 | actual LLMCaller + ASGI with continued turn, goal/give-up/error/limit |
| Abuse: generated secret is written to report or returned to bot | high | medium | R-06/09 | synthetic secret redacted in outbound next turn and JSON/MD |
| Local bank/account configuration mutates unrelated data | high | low | owner worktree only, R-04 | ephemeral accounts, injected FakeBankClient/FakeKnowledgeClient, Sentry disabled, existing Langfuse scores optional |

Use existing tests for escalation/turn cap/give-up, add focused regressions.
No rating lowers existing test depth. No architecture/API changes; existing
ASGI and caller contracts remain. Documentation and roadmap updated after checks.
