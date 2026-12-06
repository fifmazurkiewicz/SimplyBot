# Review decisions — debug-tab

| Finding | Severity | Disposition | Rationale | Re-eval |
|---|---|---|---|---|
| Drex często `pending` przy zapisie | Info | Accept | Shadow async; status w śladzie wystarcza | Po zmianie ShadowClassifier na sync snapshot |
| Brak browser e2e | Info | Accept | Vitest + pytest; pełny e2e poza zakresem P1 | Przy regresji UI Debug |
