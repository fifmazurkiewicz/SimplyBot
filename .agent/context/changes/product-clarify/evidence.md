# Verification and regressions

Sources: MONITOR request, docs/products-catalog.md mapping table,
docs/testing-strategy.md R-05/R-07/R-09/R-12/R-13.

- TDD initial red: 3 missing-session cases failed; 4 compatibility cases passed.
- Deliberate-break check: disabling the new guard caused the same 3 cases to
  fail. Source restored; 28 focused product/context/SSE tests passed.
- Final full suite after integrating #176/#179: 634 passed, 1 live test skipped,
  30 subtests passed (22.57 s). Existing deprecation/unknown-live-mark warnings.
- Ruff lint/format, mypy strict (162 files), all workspace package builds passed.
- Independent implementation-review approved. No paid calls, voice gateway
  changes, new dependencies or runtime configuration.

| Test | Behavior / regression prevented | Change making it fail |
|---|---|---|
| missing_session_product_asks_with_catalog_examples_without_retrieval | Missing product asks with 3 documented names, no query/citations, final clarification flag; arbitrary provider query cannot bypass | Removing guard or using query as authority |
| existing_session_product_retains_knowledge_path | Known product retrieves scoped tariff | Unconditional clarification |
| other_knowledge_intents_do_not_require_product | Login and stub knowledge still work without product | Applying guard to all knowledge |
| multiple_intent_clarification_keeps_precedence | Existing choice of topics comes before product question | Moving guard ahead of routing |
| fee_question_without_product_asks_instead_of_searching | #176 unscoped retrieval now asks | Restoring old retrieval behavior |
| product_clarification_then_declaration_allows_scoped_fee_question | Clarify, declare, re-ask produces correct product query | Guard before product detection or lost session |
| greeting_plus_fee_asks_for_product_without_topic_choice | Real mocked LLM -> authenticated SSE asks for product, not topic choice | Losing social collapse or ignoring missing product |

Existing retrieval/privacy, tracing, concurrent fraud and eval budget regressions
seed a known product as a precondition. Their original assertions remain,
including query redaction, ACL groups/fresh traces, monotonic ended and the six
shared-budget calls (2 classifier + 2 answer + 2 caller).

Limitation: product declaration is acknowledged by the existing #176 behavior;
the caller then repeats the fee question. No automatic replay/pending-query
state machine is introduced by this bounded change.
