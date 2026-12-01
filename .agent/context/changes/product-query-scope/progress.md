# Product query scope — FAZA 1

## Contract and scope

User-approved task: recognize catalog product aliases in LLMClassifier and enrich
safe knowledge queries with the selected product. Work only in this worktree;
conversation persistence, turns.py and roadmap belong to simplybot-claude.
No VA/voice, new dependencies, runtime configuration, or paid calls.

Bounded design: package a snapshot of the 33 catalog names/aliases, resolve
whole normalized phrases locally, discard ambiguous matches, expose the result
in Classification.slots.product_id. safe_query accepts a session product_id
fallback; a current-utterance product takes precedence. Product names come only
from the catalog. No unsupported Ragger document filters or guessed title filters
(catalog warns that titles are slugs). Existing unscoped behavior is preserved;
the conversation owner handles clarification/persistence.

## Failure scenarios and verification

Sources: user FAZA 1, docs/products-catalog.md, docs/testing-strategy.md R-05,
R-07, R-09, R-12. Ratings do not reduce existing required test depth.

| Scenario | Impact | Likelihood | Verification |
|---|---|---|---|
| Alias resolves to another product and retrieves another tariff | medium | high (new classifier change, R-12) | Offline classifier boundary tests, all catalog aliases, overlaps/ambiguity |
| Session product is lost from follow-up query | medium | medium | safe_query fallback and outbound HTTP query marker test |
| Generic savings wording pollutes a scoped ROR query | medium | medium | account/default topic tests with ROR markers |
| Abuse: arbitrary product/model text leaks into search | medium | medium | Unknown product rejected/ignored; provider query and product cannot override local projection |

## Progress

- Read instructions, catalog, risk map, classifier/knowledge/turn callers; Graft
  check OK and structural orientation obtained.
- Original unrelated edits retained in stash `pre-product-query-scope` on
  feat/s1-answer; branch created from origin/main.
- Implemented local product signal, safe_query session fallback and catalog snapshot.
- Focused final tests: 65 passed. Ruff lint/format and mypy strict green; all
  workspace packages build. Final full suite: 615 passed, 1 live test skipped,
  30 subtests passed (39.54 s).
- Independent implementation-review approved after two P2 fixes; decisions
  recorded before generating their derived Kanban.
- Implementation committed and pushed on feat/product-query-scope. PR and CI
  status reported in the handoff. Session state/turn integration
  remains owned by simplybot-claude; use safe_query(..., product_id=conversation.product_id).
