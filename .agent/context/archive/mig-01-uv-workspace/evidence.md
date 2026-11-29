# Evidence — mig-01-uv-workspace (2026-11-29, macOS arm64, uv 0.12.17)

| Kontrola | Komenda | Wynik |
|---|---|---|
| Lock + sync | `uv lock && uv sync` | 73 pakiety, CPython 3.12.14 |
| Lint | `uv run ruff check .` | All checks passed |
| Format | `uv run ruff format --check .` | 30 files already formatted |
| Typy | `uv run mypy` (strict, `services/`) | no issues in 6 source files |
| Testy | `uv run pytest -q` | 2 passed, 1 warning |
| Start | `uv run --package bot-core uvicorn bot_core.main:app --port 8000` + curl | `/health` 200 `{"status":"ok","service":"bot-core"}` |
| Start | `uv run --package mock-bank uvicorn mock_bank.main:app --port 8001` + curl | `/health` 200 `{"status":"ok","service":"mock-bank"}` |
| Docs | `uv sync --group docs && uv run mkdocs build -d <scratchpad>` | Documentation built, bez WARNING/ERROR |
| Skrypty tablicy po `ruff --fix/format` | re-render + `shasum -c` | `docs/roadmap-kanban.html` identyczny bajtowo |
| Sekrety | grep diffu po wzorcach kluczy; hosty w `uv.lock` | brak trafień; jedyny host `files.pythonhosted.org`. Gitleaks lokalnie niedostępny → SH-05 |

## Ograniczenia

- Ostrzeżenie `StarletteDeprecationWarning`: `starlette.testclient` z `httpx`
  jest przestarzałe, sugeruje pakiet `httpx2`. Nie dodano nowej, niesprawdzonej
  zależności tylko na podstawie komunikatu; do decyzji przy SH-05/MIG-02.
- Wersje zależności bez dolnych ograniczeń w `pyproject.toml`; odtwarzalność
  zapewnia `uv.lock`.
- `legacy/simplybot/` nie jest sprawdzany przez żadne narzędzie (celowo).

## Po review (2026-11-29)

| Kontrola | Wynik |
|---|---|
| `uv lock` z `exclude-newer = "14 days"` | uvicorn 0.54.0, ruff 0.17.5, watchdog 7.1.0, soupsieve 4.1.1 (starsze wydania) |
| `mkdir voice/elevenlabs && uv lock` | przechodzi (wykluczony z workspace'u) |
| `uv lock --check`, ruff, format, mypy, pytest | zielone; 2 passed |
