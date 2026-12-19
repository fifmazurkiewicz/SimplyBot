# Decisions

1. Polityka progów jest JSON-em w `docs/eval`, nie kodem CI; ten sam gate działa
   dla live raportu i bezpłatnego smoke.
2. Gate ocenia wartości absolutne: min task/intent, max timeouty, missing/unneeded
   Ragger i p95. Brak wymaganej metryki jest błędem, nie cichym pass.
3. Surowy JSON pozostaje odtwarzalnym źródłem; harness dopisuje `metrics` i `gate`.
4. CI nie dostaje poświadczeń i nie wykonuje live calls.
5. Integracja workflow czeka na merge `SB-ci-eval-smoke`, aby nie zgadywać jego komendy/artefaktu.
