# SB-eval-baseline-n-runs

## Cel

Regularny pomiar jakości odpowiedzi ma zapisywać porównywalne wyniki i kończyć CI
błędem po przekroczeniu jawnych progów regresji.

## Kryteria

- harness obsługuje wersjonowaną politykę progów i zwraca niezerowy exit code;
- raport zapisuje metryki oraz wynik gate’u, aby dało się śledzić trend;
- CI uruchamia bezpłatny smoke z progami po merge `SB-ci-eval-smoke`;
- live baseline N-runs jest jawnie opt-in, zapisany w docs i kosztuje ≤0,30 USD;
- brak sekretów i płatnych wywołań w CI.
