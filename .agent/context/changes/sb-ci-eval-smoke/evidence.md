# Evidence

Baza po rebase: `origin/main` = `b70e904` (po #250 D-119 i #253). Graft MCP niedostępny; użyto odczytu plików.

## Bramki

- `uv run ruff check .` — pass
- `uv run ruff format --check .` — pass
- `uv run mypy` — pass
- `uv run pytest -q --tb=line` — 968 passed, 2 skipped, 30 subtests passed
- `uv run python scripts/toipa_eval_harness.py --stub --runs 1 --only 1,3,M1 --label ci-eval-03-stub --out-dir /tmp/ci-eval-03` — exit 0, `meta.stub=true`, id `1,3,M1`, `gate=null`. Stub zgłosił `0/3` scenariuszy OK; CI sprawdza kod wyjścia CLI, nie próg jakości.

Po rebase zachowane `--thresholds` i `--max-estimated-cost` z #253. `_stub_client` nie przekazuje `sentry_dsn`.

## Regresje

| Test | Zachowanie | Regresja | Co go łamie |
|---|---|---|---|
| `test_stub_cli_writes_report_without_admin_or_live_services` | `--stub` zapisuje JSON/MD bez `ADMIN_*`, OpenRouter i Raggera | CI wymaga żywych usług albo pada bez raportu | usunięcie `--stub` albo wymóg poświadczeń na ścieżce stub |
| `test_live_cli_without_admin_credentials_exits_2` | bez `--stub` i bez poświadczeń exit 2 | harness live startuje bez admina | pominięcie sprawdzenia `ADMIN_*` |

## Ryzyka pozostałe

- Lokalne `--stub` bez `--out-dir` zapisuje do `docs/eval`.
- CI nie publikuje raportu z `/tmp/ci-eval-03`.
