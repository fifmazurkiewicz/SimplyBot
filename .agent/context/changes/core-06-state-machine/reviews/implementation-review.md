# Implementation review — core-06-state-machine

- **Date:** 2026-11-29
- **Base / scope:** worktree `.worktrees/cursor`, branch `feat/s1-persona-flow`
- **Reviewer:** świeży subagent (composer-2.5-fast) + drugi pass po fix REV-001…004
- **Outcome:** **APPROVE** (po zamknięciu findingów)

## Plan coverage

| Kryterium | Status |
|---|---|
| Flow jako dane; S1 block_card | OK (`definitions.py`, `FlowEngine`) |
| `start_flow` / `continue_flow` | OK |
| list → select → prepare → confirm → commit; jedyny caller commit | OK |
| odmowa, TTL, not_owner, invalid_state, idempotencja | OK + testy |
| confirmation_id poza zdaniami | OK + test |
| ASGI mock-bank; R-04 / R-10 | OK (R-10 dodany po REV-001) |
| bez classifier/router; minimalny turns hook | OK + test turns |

## Findings (zamknięte)

| ID | Severity | Status |
|---|---|---|
| REV-001 | medium | done — test timeout commit |
| REV-002 | medium | done — roadmap sync |
| REV-003 | medium | done — commit/push |
| REV-004 | low | done — test run_turn hook |

## Test evidence

52 passed (`uv run pytest services/bot-core`); ruff + mypy clean; deliberate break consent → RED.
