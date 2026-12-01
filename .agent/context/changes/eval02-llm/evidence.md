# Verification — EVAL-02

- Initial red: 9 failed, 2 passed (default spend mode, nonfinite limits,
  unsettled request, provider failures and shared-budget integration).
- Green final eval suite: 64 passed, real OpenRouterClient/LLMClassifier/
  KnowledgeAnswerer/LLMCaller + ASGI with MockTransport, no live calls.
- Full suite before final refusal guard: 538 passed, 1 live-Ragger test skipped,
  30 subtests; existing Starlette/unknown live_network mark warnings only.
- Final lint and format pass; mypy 134 source files pass; all 3 packages build.
- Default CLI all SC-01…06: exit 0, spent=0; JSON/MD generated (gitignored).
- Deliberate-break: removed unsettled-request refusal temporarily; focused test
  failed with DID NOT RAISE; restored guard and eval suite passed.
- Independent review: review_eval02 found exact-budget escalation regression;
  red reproduced, fixed with distinct unsettled/spent checks; independent
  rerun 22 focused tests passed, approve. Refusal latch subsequently covered
  by new red/green regression (64 total eval tests); independent final
  rerun 23 focused tests passed, approve.
- No paid/live LLM quality measurement; goal remains caller declaration with
  verified=false, no bank-state verification. Reports redact existing patterns;
  regex redaction does not establish safety for arbitrary real personal data.

## Regression table

| Test | Expected behavior | Regression caught / break |
|---|---|---|
| cli_defaults_to_stub_without_opt_in | no charge even with key present | make paid mode default |
| budget_rejects_nonfinite_or_nonpositive_limit | finite positive cap only | remove finite/positive validation |
| unsettled_request_blocks_followup_spend | unknown charge halts spend | remove pending reservation guard |
| llm_run_reports_failure_without_retry | timeout/HTTP/missing usage/malformed classifier produce failed report | remove runner failure checks |
| llm_run_uses_generated_turn_and_shared_budget_in_reports | real generated follow-up reaches bot; all 6 charges in JSON/MD | omit answerer injection or use separate budget |
| paid_mode_requires_key | flag/env without key refuses | allow paid mode without process key |
| explicit_stub_overrides_environment_flag | explicit offline wins | reverse precedence |
| real_caller_accepts_all_scenarios | structured LLM moves for SC-01…06 | reject scenario input or stop using client result |
| generated_secret_is_redacted_before_next_turn_and_report | email/secret omitted | remove redact before forwarding/reporting |
| valid_escalation_at_exact_budget_limit_is_pass | terminal escalation remains pass | check spent cap before terminal route |
| refused_reservation_stops_run_even_if_smaller_request_would_fit | no further calls after cap refusal | remove blocked latch |

Existing tests retain give_up, turn cap, escalation, malformed caller output,
local JSON/MD scores and optional Langfuse behavior coverage.

- GitHub CI run 46637994218: success on d8a4dc7, all 3 jobs
  (Gitleaks, Python, UI), including simulator CLI smoke and final full tests.
