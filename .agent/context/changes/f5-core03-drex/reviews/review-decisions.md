# Dyspozycje przeglądu CORE-03

## REV-001 — pierwszeństwo budżetu LLM

- Finding: [implementation-review.md](implementation-review.md)
- Severity: medium
- Impact: correctness; shadow mógł odebrać środki bieżącej klasyfikacji LLM.
- Decision: Fix now
- Owner: agent wykonujący CORE-03
- Rationale: wariant best-effort jest jawnie dopuszczony przez właściciela; LLM wykonuje się przed startem pracy Drex w tle. Brak oczekiwania na Drex i wspólny limit pozostają zachowane.
- Status: verified
- Follow-up: [plan.md](../plan.md), krok 2–3
- Evidence: [evidence.md](../evidence.md), test_last_available_budget_goes_to_llm_not_shadow; 17 testów PASS po poprawce.
