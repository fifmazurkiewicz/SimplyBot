# Decisions — mig-03-remove-legacy

| ID | Decyzja | Rationale |
|---|---|---|
| D-MIG03-1 | Wykonać MIG-03 teraz, mimo roadmapowej zależności od CORE-08 i MIG-05 | Koordynator: nowe ścieżki nie używają legacy; zależność nieaktualna. **Zaakceptowane przez koordynatora.** |
| D-MIG03-2 | Zachować krótką notkę historyczną w `docs/development.md` z SHA | Ułatwia odszukanie starego kodu w gicie bez trzymania drzewa. |
| D-MIG03-3 | Usunąć exclude `legacy` z ruff/mypy | Katalog znika — exclude zbędny. |
| D-MIG03-4 | Archiwum `.agent/context/archive/**` i skille — nie edytować | Historyczne zapisy; nie są runtime. |
