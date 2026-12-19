# Evidence — SB-sentry-usuniecie

## TDD red

```
uv run pytest datasets/tests/test_sentry_removed.py -q
3 failed
```

## Green

```
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest -q
900 passed, 2 skipped, 30 subtests passed
```

Po rebase na `origin/main` `b70b7e5` ten sam zestaw: 900 passed, 2 skipped.

## Deliberate break

Przywrócono `"sentry-sdk[fastapi]>=2.0"` w `services/bot-core/pyproject.toml`.
`test_services_do_not_ship_sentry_sdk_or_monitoring_modules` failed. Przywrócono usunięcie i `uv lock`.

## Regression table

| Test | Zachowanie | Regresja | Zmiana, która psuje test |
|---|---|---|---|
| `test_services_do_not_ship_sentry_sdk_or_monitoring_modules` | Brak SDK, modułów i testów Sentry | Produkt znów instaluje Sentry | dopisanie `sentry-sdk` albo `monitoring.py` |
| `test_settings_have_no_sentry_fields` | Konfiguracja bez DSN/release | Zmienne Sentry wracają do Settings | pole `sentry_dsn` |
| `test_current_product_docs_do_not_offer_sentry_setup` | Bieżące docs nie każą konfigurować Sentry | Dokumentacja znów obiecuje monitoring | `docs/monitoring.md` albo wiersz DSN w installation |
