# Research — mig-03-remove-legacy

## Dowód: brak zależności services/ i ui/ od legacy/

- `rg legacy` w `services/` → 0 trafień.
- `rg legacy` w `ui/` → 0 trafień.
- Skan importów (`legacy/simplybot`, `legacy.simplybot`, `from/import simplybot`)
  w `services/` i `ui/` → brak.
- Root `pyproject.toml` workspace: members `services/*`, `voice/*`; legacy poza
  workspace (tylko `extend-exclude` / mypy `exclude`).
- `.github/workflows/` → brak odwołań do `legacy/`.

## Odwołania do usunięcia / przepisania

| Plik | Zmiana |
|---|---|
| `legacy/` | usunąć drzewo |
| `pyproject.toml` | usunąć `legacy` z ruff/mypy exclude |
| `README.md` | usunąć zdanie o `legacy/simplybot/` |
| `docs/development.md` | usunąć linię struktury + notka historyczna |
| `docs/installation.md` | sekcja „Stary prototyp” → historyczna |
| `docs/api-reference.md` | usunąć odnośnik do kodu legacy |
| `docs/roadmap.md` | MIG-03 Done; zależność CORE-08/MIG-05 zniesiona |

## Graft

`npx @nanonets/graft check` → Permission denied; użyto focused `rg`.

## SHA przed usunięciem

`50bea29f861c158396461a9cc3a38905470a8bf3` (HEAD `feat/s1-persona-flow` przed MIG-03).
