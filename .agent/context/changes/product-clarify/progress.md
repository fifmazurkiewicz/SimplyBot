# Product clarification

## Scope and contract

User request: branch feat/product-clarify from origin/main; fees_question on
knowledge route without a session product must ask which product, with 2–4
catalog examples, without Ragger. Offline tests, PR, no force push or merge.

Bounded implementation: local response template, guard after existing routing
and before knowledge query. Use Conversation.product_id with the exact field
contract from open #176. Do not copy #176/#179 implementations or fixtures.
Those PRs provide product detection/persistence and scoped query construction.
Both have now merged; origin/main fa22809 is integrated locally. The product
field is therefore no longer part of the final PR diff.
No pending-question state machine, voice gateway, prompt, or deployment changes.

## Risk scenarios (docs/testing-strategy.md)

| Failure | Impact | Likelihood | Source / check |
|---|---|---|---|
| Fee question without account gets an unrelated tariff | medium | high | User request, catalog mapping table, R-05/R-12; turn integration: no knowledge request, catalog examples, final event |
| Existing session product still causes a clarification loop | medium | medium | #176 session contract; known product follows existing knowledge path |
| Login/meta/low-confidence routing changes accidentally | medium | medium | R-12/R-13; regression cases preserve routing precedence |
| Abuse: injected query/product instructions leak to knowledge | high | medium | R-07/R-09; forged search_query cannot bypass missing session guard |

No risk rating is reduced. Test depth: offline run_turn/SSE integration and
existing suite; no live provider evaluation because prompt/model is unchanged.

## Progress

- Main verified: #176/#179 still open. Branch created from origin/main.
- Graft stale index rebuilt locally; structural repo orientation obtained.
- TDD: 3 expected missing-product failures, 4 passes; implementation green.
- Existing retrieval/tracing/fraud/budget tests now seed a known session product
  so they retain their original checks, including all six paid-boundary fake calls.
- Independent first review: approve, 32 focused tests passed.
- #176/#179 merged by owner; origin/main fa22809 integrated without conflicts.
- Integration checks: 28 product/context/SSE tests passed; mypy/lint/format green.
- Final full suite: 634 passed, 1 live test skipped, 30 subtests (22.57 s).
- Deliberately disabling the guard made all 3 missing-session cases fail;
  restored source and all 28 focused product/context/SSE tests passed again.
- Final independent review vs origin/main fa22809: approve, 28 tests independently passed.
- Final lint, format, mypy (162 source files), build of all workspace packages green.
- Ready for push/PR. Remote PR and CI status are reported in the user handoff.
