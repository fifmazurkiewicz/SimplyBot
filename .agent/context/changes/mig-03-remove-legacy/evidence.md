# Evidence — mig-03-remove-legacy

## Precondition proof

- `rg` / Grep: 0 trafień `legacy` w `services/` i `ui/`.
- Import scan: `import-scan-bad: none`.
- Pre-delete SHA: `50bea29f861c158396461a9cc3a38905470a8bf3`.

## Commands (2026-11-29)

| Command | Result |
|---|---|
| `git rm -r legacy` | 17 plików usuniętych |
| `uv run python scripts/render_roadmap_kanban.py` | wrote `docs/roadmap-kanban.html` |
| `uv run ruff check .` | All checks passed |
| `uv run ruff format --check .` | 164 files already formatted |
| `uv run mypy` | Success: 60 source files |
| `uv run pytest -q` | 147 passed, 23 subtests |
| `cd ui && npm ci && npm run lint && npm run typecheck && npm test && npm run build` | biome OK; tsc OK; 24 tests; vite build OK |
| `git push` + CI `46292769851` on PR #4 | success: Gitleaks, Python, UI |

## Surfaces changed

- Deleted: `legacy/**`
- `pyproject.toml`, `README.md`, `docs/{development,installation,api-reference,roadmap,roadmap-kanban}.md|html`
- `.agent/context/changes/mig-03-remove-legacy/**`
