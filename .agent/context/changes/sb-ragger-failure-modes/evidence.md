# Evidence

## Bramki

- `uv run pytest services/bot-core -q`: 690 passed, 1 live skipped.
- ruff check / format-check: pass.
- mypy services: pass.
- build wszystkich pakietów: pass.

## Regresje

| Test | Zachowanie | Regresja | Co go łamie |
|---|---|---|---|
| `test_ragger_failure_is_honest_and_has_specific_debug_code_without_retry[timeout]` | uczciwa odpowiedź + `timeout` | cisza, retry lub wspólny kod | scalenie timeoutu z HTTP |
| wariant `500` | kod `http_5xx` | brak rozróżnienia awarii dostawcy | ogólny catch HTTP |
| wariant `401` | kod `http_401` | auth nierozpoznane | samo `raise_for_status` |
| wariant `403` | kod `http_403` | scope nierozpoznany | samo `raise_for_status` |

Każdy wariant potwierdza jedno żądanie i brak syntetycznej prywatnej treści w SSE/Debug.
