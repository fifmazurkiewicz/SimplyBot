# Review decisions

## REV-001 — Missing retrieval-table product signals

- Finding: [implementation-review.md](implementation-review.md)
- Severity: medium (P2)
- Impact: correctness; documented inputs lose tariff scope.
- Decision: Fix now
- Owner: Codex implementer
- Rationale: Catalog mapping table is part of the requested alias contract.
- Status: verified
- Follow-up: Specific aliases participate in ambiguity resolution; generic table signals are fallbacks. Explicit product wins over generic savings wording.
- Evidence: [evidence.md](../evidence.md); 65 focused cases pass, including all added signals, multi-product ambiguity and ROR precedence.

## REV-002 — Specific table aliases must retain ambiguity

- Finding: [implementation-review.md](implementation-review.md)
- Severity: medium (P2)
- Impact: correctness; Inteligo + konto zero selected Inteligo.
- Decision: Fix now
- Owner: Codex implementer
- Rationale: Two independently named products must not select a tariff.
- Status: verified
- Follow-up: Move konto zero/studenckie into normal span matching; reserve fallbacks for generic signals.
- Evidence: 65 focused cases pass, including Inteligo + konto zero returning no product.
