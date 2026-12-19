# Plan

## Ryzyka

| Scenariusz | Wpływ | Prawdopodobieństwo | Test | Źródło |
|---|---|---|---|---|
| Regresja jakości przechodzi CI | wysoki | średnie | syntetyczny raport poniżej progu → exit 1 | karta |
| Brak metryki jest uznany za pass | wysoki | średnie | missing/null → fail closed | karta, CI |
| CI uruchamia płatne wywołania | wysoki | niski | workflow bez `.env`/sekretów/live URL | AGENTS, karta |
| Próg jest tak ostry, że smoke jest flaky | średni | średnie | stały offline fixture i progi opisane | SB-ci-eval-smoke |
| Baseline przekracza 0,30 USD | średni | średnie | preflight szacunku i jawny podzbiór N=2 | polecenie właściciela |

## Etapy

1. TDD: ewaluator polityki i zachowanie CLI/JSON.
2. Polityka progów + dokumentacja użycia/trendu/kosztu.
3. Po merge zależności: merge `origin/main`, podłączenie smoke do gate’u CI.
4. Jeden baseline N-runs ≤0,30 USD, zapis wyników.
5. Pełne bramki, implementation review, PR do main.
