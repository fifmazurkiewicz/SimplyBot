# Plan — mig-03-remove-legacy

**Status:** zaakceptowane przez koordynatora (2026-11-29)

## Acceptance

1. Brak katalogu `legacy/`.
2. Brak runtime/docs odwołań wskazujących, że kod nadal leży w `legacy/simplybot/` (poza notką historyczną z SHA).
3. `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy`, `uv run pytest` zielone.
4. UI: `npm run lint` / `npm test` / `npm run build` zielone (jeśli job UI w CI).
5. Roadmapa: MIG-03 Done; zależność CORE-08/MIG-05 zaktualizowana; kanban odświeżony.
6. Push na `feat/s1-persona-flow`; CI na PR #4 zielone.

## Tasks

| # | Task | Verify |
|---|---|---|
| T1 | Usunąć `legacy/` (`git rm -r legacy`) | `test ! -d legacy` |
| T2 | `pyproject.toml`: usunąć exclude legacy (ruff, mypy) | grep brak |
| T3 | README + docs (development, installation, api-reference) | notka historyczna z SHA |
| T4 | Roadmapa MIG-03 Done + render kanban | status Done |
| T5 | Lint, mypy, pytest, UI checks | exit 0 |
| T6 | Commit + push + CI watch | PR #4 green |
| T7 | Implementation-review | APPROVE |

## Risk / tests

Usunięcie martwego kodu — niski wpływ runtime. Głębokość: smoke lint/test/CI.
Abuse N/A (brak nowego API).
