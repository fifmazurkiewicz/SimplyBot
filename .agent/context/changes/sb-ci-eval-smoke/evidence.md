# Evidence

Baza po rebase: `origin/main` = `e7fe4e5`. Graft MCP niedostępny; `graft check` / `graft build` lokalnie.

## Bramki

- `uv run ruff check .` — pass
- `uv run ruff format --check .` — 510 files already formatted
- `uv run mypy` — Success: no issues found in 199 source files
- `uv run pytest -q --tb=line` — 923 passed, 2 skipped, 30 subtests passed
- `uv run python scripts/toipa_eval_harness.py --stub --runs 1 --only 1,3,M1 --label ci-eval-03-stub --out-dir /tmp/ci-eval-03` — exit 0, `meta.stub=true`, id `1,3,M1`. Stub zgłosił `0/3` scenariuszy OK; CI sprawdza kod wyjścia CLI, nie próg jakości (to karta `SB-eval-baseline-n-runs`).

## Regresje

| Test | Zachowanie | Regresja | Co go łamie |
|---|---|---|---|
| `test_stub_cli_writes_report_without_admin_or_live_services` | `--stub` zapisuje JSON/MD bez `ADMIN_*`, OpenRouter i Raggera | CI wymaga żywych usług albo pada bez raportu | usunięcie `--stub` albo wymóg poświadczeń na ścieżce stub |
| `test_live_cli_without_admin_credentials_exits_2` | bez `--stub` i bez poświadczeń exit 2 | harness live startuje bez admina | pominięcie sprawdzenia `ADMIN_*` |

TDD (wcześniej na `abd8a1e`): `--stub` nierozpoznane, SystemExit 2. Celowe zepsucie `if False and args.stub` dało exit 2; przywrócone.

## Ryzyka pozostałe

- Lokalne `--stub` bez `--out-dir` zapisuje do `docs/eval`.
- CI nie publikuje raportu z `/tmp/ci-eval-03`.
- Jeśli PR `SB-sentry-usuniecie` wejdzie pierwszy, `_stub_client` musi przestać przekazywać `sentry_dsn`.
