# Disposition CORE-16

## REV-001 — YAML null wywołuje traceback po zmianie licznika

- Finding: implementation-review.md#rev-001
- Severity: medium
- Impact: correctness, privacy (traceback ujawnia lokalne ścieżki)
- Decision: Fix now
- Owner: agent implementujący CORE-16
- Rationale: CLI ma bezpiecznie odrzucać każde błędne wejście; licznik tur wymaga listy.
- Status: verified
- Follow-up: ../plan.md — walidator; ../progress.md
- Evidence: ../evidence.md — red dla null, green po row_count; 62 passed, 30 subtests, ruff check/format.
