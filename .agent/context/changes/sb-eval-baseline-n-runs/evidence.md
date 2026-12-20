# Evidence

## TDD i regresje

| Zachowanie | Dowód | Wynik |
|---|---|---|
| Gate przechodzi dokładnie na granicy | `test_quality_gate_passes_metrics_at_policy_boundaries` | pass |
| Regresja i brak metryki kończą się fail-closed | `test_quality_gate_fails_closed_for_regressions_and_missing_metrics` | pass |
| CLI zapisuje metryki/naruszenia i zwraca exit 1 | `test_report_cli_persists_metrics_and_returns_failure_for_regression` | pass |
| Koszt ponad limitem jest odrzucony przed poświadczeniami i siecią | `test_cli_refuses_over_budget_before_credentials_or_network` | pass |

Skupiony przebieg: `10 passed`; Ruff check: pass. Pierwszy czerwony przebieg:
2 testy gate’u failed (`evaluate_thresholds` nie istniało), 5 passed.

Pełny przebieg przed integracją zależności: Ruff check pass, Ruff format check
532 pliki, pytest 966 passed / 2 skipped / 30 subtests (znane ostrzeżenia httpx2
i niezarejestrowany marker live_network).

## Live baseline (zatwierdzony limit 0,30 USD)

- 2026-12-19, własny bot-core `:18085`, po zakończeniu zatrzymany.
- N=2, zakres `1,2,5,M1,M2`, 14 tur.
- task success 80%, intent accuracy 100%, timeouty 0, missing/unneeded Ragger 0/0.
- p50/p95 7077/10092 ms; gate PASS.
- szacowany koszt 0,135 USD; konserwatywny preflight 0,175 USD.
- M2 powtarzalnie 0/2: oczekiwano answer, zaobserwowano abstain. Wynik zachowany,
  progi nie zostały dopasowane po pomiarze.

Raporty: `docs/eval/h4-baseline-2026-12-19.{json,md,html}`.

## Zależność

`feat/sb-ci-eval-smoke` pozostaje lokalną gałęzią innego worktree; brak PR i brak
merge do `origin/main` podczas tego etapu. Integracja workflow czeka na merge.
