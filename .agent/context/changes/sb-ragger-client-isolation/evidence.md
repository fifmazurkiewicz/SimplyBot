# Evidence

## Bramki

- `uv run pytest services/bot-core -q`: 686 passed, 1 live-network skipped.
- `uv run ruff check .`: pass.
- `uv run ruff format --check .`: 489 files formatted.
- `uv run mypy services`: pass (168 source files).
- `uv build --all-packages --out-dir /tmp/simplybot-ragger-client-dist`: pass.
- Po REV-001: mypy source + 48 testów klienta/kontraktu/wiringu: pass.
- Po rebase na `origin/main` (`098bab1`): 686 passed / 1 live skipped, ruff,
  format-check i mypy ponownie pass.

## Tabela regresji

| Test | Zachowanie | Regresja | Zmiana powodująca fail |
|---|---|---|---|
| `test_maps_citation_and_trace_and_redacts_outbound_query` | cytat, trace i redakcja | utrata śladu/PII na przewodzie | pominięcie walidacji lub redakcji search |
| `test_http_proxy_posts_target_group_simplybot_to_ragger` | upload do właściwej grupy | dokument poza ACL bota | zmiana targetu lub endpointu |
| `test_default_knowledge_client_is_http` | jeden klient obsługuje oba porty | ponowne rozdzielenie adapterów | osobne obiekty w wiring |
| testy błędów/timeoutów istniejących modułów | jedna próba, bez fake | retry lub fałszywy dowód | retry/fallback w centralnym kliencie |
