# Evidence

## Bramki

- test celowany: 21 passed;
- pełny bot-core przed rebase: 692 passed, 1 live skipped;
- po rebase na `origin/main` (`1e4f565`): 697 passed, 1 live skipped;
- ruff check / format-check: pass;
- mypy services: pass;
- build wszystkich pakietów: pass.

## Regresje

| Test | Zachowanie | Regresja | Co go łamie |
|---|---|---|---|
| `test_import_main_does_not_expose_or_create_an_app` | import nie wystawia/tworzy app | lokalne ustawienia psują collection | przywrócenie modułowego `app`/`__getattr__` |
| `test_uvicorn_factory_loads_create_app_in_a_process` | Uvicorn ładuje fabrykę | komenda startowa nie działa | błędny import string lub brak `--factory` |
