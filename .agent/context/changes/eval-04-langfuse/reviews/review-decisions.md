# Review decisions — EVAL-04

Review: drugi przebieg w tej samej sesji (nie niezależny).

| ID | Ustalenie | Decyzja |
|---|---|---|
| F-01 | Redakcja regexowa nie wykrywa imion/adresów | Accept (dane fikcyjne, D-83/OPS-02); trigger: dane prawdziwe → redakcja modelowa |
| F-02 | Brak tokenów usage (tylko koszt) | Defer: `Completion` nie niesie tokenów; zmiana w `openrouter.py` poza minimalnym zakresem |
| F-03 | Brak diagramu Archify dla nowego przepływu danych | Defer do handoffu (zgłoszone właścicielowi) |
| F-04 | Wątek wysyłający jest daemonem: przy zamknięciu procesu ostatnie trace'y mogą zginąć | Accept, nie psuje rozmowy |
| F-05 | Tury po `ended`/odpowiedzi 409 nie są trace'owane | Accept (brak tury) |
