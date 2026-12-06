# Roadmap kanban — zwijane sekcje

## Goal

Mniej scrollowania na `docs/roadmap-kanban.html`: sekcje „Kluczowe decyzje”
(domyślnie zwiniete, z licznikiem) i „Kamienie milowe” (domyślnie rozwinięte)
jako natywne `<details>`, stan w `localStorage`, przycisk Rozwiń/Zwiń wszystko —
tylko w rendererze `scripts/render_roadmap_kanban.py` (+ wygenerowany HTML).

## Status

- [x] Branch `feat/roadmap-collapsible` od `origin/main` (worktree `.worktrees/cursor`)
- [x] Renderer: `<details>` decyzji (grupy po obszarze) + kamieni milowych
- [x] localStorage + Rozwiń/Zwiń wszystko; a11y (natywne details, focus)
- [x] Przerender `docs/roadmap-kanban.html`
- [x] Test: `datasets/tests/test_render_roadmap_kanban.py` (asercja `<details>` decyzji)
- [x] PR #205 + CI zielone (`ce78e24`, run `47673637545`) → **ready to merge** (bez merge)

## Notes

Granice: renderer + wygenerowany HTML. `roadmap_server.py` bez zmian (importuje
`build()`). Bez zmiany treści `docs/roadmap.md` / wizji.

Weryfikacja lokalna: `uv run pytest datasets/tests/test_render_roadmap_kanban.py`
(2 passed), `ruff check` OK, render wrote `docs/roadmap-kanban.html`.
CI: Gitleaks + Python + UI — pass.
