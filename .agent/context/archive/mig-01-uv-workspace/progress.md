# Progress — mig-01-uv-workspace

| Krok | Status | Data | Notatka |
|---|---|---|---|
| P-1 legacy + usunięcie Poetry/requirements | Done | 2026-11-29 | `git mv` zachowuje historię |
| P-2 root workspace | Done | 2026-11-29 | root zależy od członków → `uv sync` instaluje całość; wykluczone `.agents`, `.claude`, `.cursor`, `.codex`, `graft`, `legacy` |
| P-3 serwisy + testy `/health` | Done | 2026-11-29 | |
| P-4 weryfikacja | Done | 2026-11-29 | `evidence.md` |
| P-5 dokumentacja | Done | 2026-11-29 | installation, development, README (szybki start), noty legacy |
| P-6 sekrety | Done | 2026-11-29 | Gitleaks w SH-05 |
| P-7 review + commit | Done | 2026-11-29 | review: Revise, REV-002…006 poprawione; REV-001 (lint datasets/) przekazany właścicielowi — po stronie feat/intent-datasets |

Odstępstwo od planu: `scripts/` sformatowane przez ruff (bez zmiany wyniku);
`E501` wyłączone tylko dla `scripts/render_roadmap_kanban.py` (szablony HTML).
mypy obejmuje tylko `services/`.
