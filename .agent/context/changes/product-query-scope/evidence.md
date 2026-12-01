# Verification

- Initial TDD run: 13 behavior failures (missing product slot / safe_query keyword)
  plus an async test harness error, corrected to stdlib asyncio.run; 4 passed.
- Green focused run after implementation: 56 passed; after review fix: 64 passed.
- Deliberate break: removing product_query enrichment caused all 4 selected
  session/wire marker cases to fail. Restored source, focused tests green.
- Full pytest before review fix: 606 passed, 1 live-network test skipped,
  30 subtests passed. Final full suite recorded in progress.md.
- Ruff lint/format and mypy strict passed. All four workspace packages built.
- No live provider calls, paid eval, VA/voice edits, or turn/state changes.

| Test | Behavior | Regression caught / change making it fail |
|---|---|---|
| packaged_catalog_matches_documented_names_and_aliases | All 33 catalog entries and aliases match shipped data | Missing/changed fixture name or alias |
| model_cannot_supply_a_product_absent_from_utterance | Provider cannot invent product slot | Allowing arbitrary provider product_id |
| utterance_alias_exposes_product_without_model_slot | Local aliases/signals expose product without provider support | Missing mapping, normalization, overlap or fallback precedence |
| ambiguous_multiple_and_substring_aliases_do_not_guess | Shared/independent products and partial words do not pick a tariff | First-match or substring matching |
| session_product_scopes_query_without_savings_default | Session product appears in transfer/account/default query | Dropping enrichment or keeping savings fallback for ROR |
| current_product_overrides_session_and_untrusted_text_stays_out | Current product wins; unknown IDs cannot inject text | Reversed precedence or raw ID interpolation |
| product_marker_reaches_ragger_wire_offline | Actual HTTP payload preserves product name and ACL group | Adapter dropping query marker or altering group scope |
| greeting_plus_single_request_answers_without_choice (existing) | Product scope survives social + knowledge routing | Losing product enrichment in the classifier search query |
