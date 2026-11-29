# Plan — mig-01-uv-workspace

| # | Krok | Wynik |
|---|---|---|
| P-1 | `git mv simplybot legacy/simplybot`; usunąć Poetry `pyproject.toml`, `requirements.txt`, `requirements-docs.txt` | legacy poza workspace'em |
| P-2 | Root `pyproject.toml` (wirtualny, `package = false`), workspace `services/*`, `voice/*`; grupy `dev` (domyślna) i `docs`; konfiguracja ruff/mypy/pytest; `.python-version` = 3.12 | |
| P-3 | `services/bot-core` i `services/mock-bank`: `uv_build`, `src/`, FastAPI `create_app()` + `GET /health`, test behawioralny `/health` | |
| P-4 | `uv lock && uv sync`; ruff, format, mypy, pytest; `uvicorn` + `curl /health` dla obu serwisów | `evidence.md` |
| P-5 | `docs/installation.md`, `docs/development.md` → uv; nota w README; nota „legacy” w `usage.md`/`api-reference.md`/`architecture.md` (pełne przepisanie w MIG-08) | |
| P-6 | Sprawdzenie diffu i `uv.lock` pod kątem sekretów | |
| P-7 | Review (świeży subagent) → commit | |

**Decyzje:**
- `voice/*` w globie workspace'u, ale bez pustych pakietów (VA-02 / EB-02).
- `pydantic-settings` przychodzi z MIG-02 razem z pierwszą realną konfiguracją;
  `/health` jej nie potrzebuje.
- Porty 8000 / 8001 według ADR 0001 §6.
- `pytest --import-mode=importlib`, unikalne nazwy plików testów (mypy).

**Ryzyka (mapa SH-07 jeszcze nie istnieje):**

| Scenariusz | Wpływ | Prawd. | Test |
|---|---|---|---|
| Serwis nie startuje po świeżym `uv sync` | niski | niski | smoke `/health` (pytest + uvicorn) |
| Sekret trafia do commita (lock, config) | wysoki | niski | przegląd diffu; Gitleaks w SH-05 |
| Narzędzia jakości łapią legacy i blokują CI | niski | średni | `extend-exclude` + przebieg z roota |
