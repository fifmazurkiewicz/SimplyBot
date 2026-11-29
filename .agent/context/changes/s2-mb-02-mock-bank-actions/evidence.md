# Integracja MB-02 — dowody

| Test | Zachowanie / źródło | Regresja | Zmiana wywołująca błąd |
|---|---|---|---|
| test_search_text_is_not_retained_in_audit | wyszukiwanie działa, audyt bez treści wejściowej na sukcesie i odmowie; docs/actions.md | PII w audycie | przywrócenie counterparty w params |
| test_concurrent_commits_send_only_one_password_reset | jeden reset, równoczesne commity zwracają zapisany wynik; ADR §4 | podwójna akcja | usunięcie BEGIN IMMEDIATE |

Red: oba testy wykazały rzeczywisty błąd przed poprawką. Green: pełny pytest 262 passed +30 subtests; ruff check/format, mypy zielone. Deliberate break: usunięcie BEGIN IMMEDIATE → 1 failed, dwa rekordy resetu; poprawka przywrócona. Build obu pakietów zielony przed poprawką; CI sprawdza końcowy build.
