# SB-doc-titles-dates — progress

- Branch: `feat/sb-doc-titles-dates` (base `origin/main` 076be38). Decision: D-128 (`docs/vision.md`).
- Graft MCP/CLI unavailable (connection closed / permission denied); focused `rg` used.
- Source of truth: Ragger `docs/api/search.openapi.yaml` 2.1.0 (PR #278), copied verbatim.

## Failure scenarios (ratings are a proposal; owner has not confirmed)

| ID | Scenario | Impact | Likelihood | Verification |
|---|---|---|---|---|
| DT-1 | Older Ragger returns a slug as `title` → user sees/hears a file slug | medium | medium | pytest `humanize_title`, search hit mapping |
| DT-2 | Voice reads a slug/file name instead of a readable title | medium | medium | existing `spoken_source_name` tests + hit-level humanize |
| DT-3 | Missing dates (older Ragger) break list or sorting | medium | medium | vitest: undated docs keep server order; pytest: `None` dates |
| DT-4 | Malformed date string crashes the list | low | low | UI parses defensively (invalid → no date) |

## Evidence

- pytest (whole workspace): 1075 passed, 2 skipped (live/paid smokes); ruff, mypy clean.
- vitest 209 pass; tsc clean; biome (only pre-existing warnings); Playwright e2e 22 pass (system Chrome).

## Not verified

- Live Ragger 2.1.0 (no `RAGGER_*` key here): response shapes follow the contract only.
- Independent review not available: second pass by the same session.
