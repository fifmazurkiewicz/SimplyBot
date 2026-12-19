# Review decisions

## REV-001 — brak jawnego wspólnego protokołu klienta Raggera

- Finding: `implementation-review.md#findings`
- Severity: low
- Impact: plan fidelity
- Decision: Fix now
- Owner: implementujący agent
- Rationale: jeden moduł i implementacja nie spełniały literalnie kryterium „jeden interfejs”.
- Status: verified
- Follow-up: dodano `RaggerClient` łączący port wiedzy i dokumentów.
- Evidence: `../evidence.md` — mypy i 48 testów celowanych po poprawce.
