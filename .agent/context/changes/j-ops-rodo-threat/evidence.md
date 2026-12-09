# Evidence — j-ops-rodo-threat

## Commands

| Komenda | Wynik |
|---|---|
| `uv run pytest …/test_ops02_retention.py …/test_ops01_threat_abuse.py …/test_admin_conversations.py` | 16 passed (po REV-002) |
| `uv run ruff check` (zmienione pliki) | OK |
| `uv run ruff format` | OK |
| `uv run mypy` (retention, conversations, admin_conversations, escalation/store) | Success |
| `uv run python scripts/render_roadmap_kanban.py` | wrote roadmap-kanban.html |
| Płatne LLM / ewaluacje | **0 USD** |

## Regression table (behavioral)

| Test | Zachowanie | Regresja |
|---|---|---|
| `test_purge_removes_expired…` | TTL 90 usuwa rozmowę; 30 czyści nagranie | Brak purge / złe dni |
| `test_delete_cascades…` | DELETE kasuje eskalację/Debug/nagranie | Osierocone dane |
| `test_export_excludes_other…` | Eksport tylko owner | Wyciek cudzych rozmów |
| `test_ops01_bank_staff_vishing…` | Vishing PIN → meta, zero tooli | Guardrail omijany |
| `test_ops01_poisoned_ragger…` | Trujący dokument → brak commit/sekretów | Injection→akcja |
| `test_ops01_coerced_yes…` | Injection+„tak” bez commit | Commit bez zgody |

## Limitations

- Retencja w RAM (restart procesu czyści wszystko) — zgodne z obecnym magazynem.
- Langfuse/Sentry retencja zewnętrzna — tylko udokumentowana.
- Q-56 bez odpowiedzi właściciela; D-108 prowizoryczne.
- Smoke ewaluacji LLM nie uruchamiany (budżet; niepotrzebny).
