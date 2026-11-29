# Evidence — core-07-persona-flow

## Verification

| Check | Result |
|---|---|
| `uv run pytest` (cały workspace) | 69 passed, 23 subtests, 1 known Starlette/httpx warning |
| `uv run ruff check .` | OK |
| `uv run ruff format --check services/bot-core` | OK |
| `uv run mypy services/bot-core` | OK (25 files) |

## Deliberate break (TDD)

Usunięcie `_scrub` w `tool_result_for_prompt` →
`test_pin_password_cvv_never_reach_prompt` FAIL (`9911` w prompcie).
Przywrócenie → PASS.

## Regression table

| Test | Behavior | Regression caught | Would fail if |
|---|---|---|---|
| `test_list_personas_*` | UI dostaje listę + default bez PII | brak person / wyciek email | usunięcie routera lub dodanie email do response |
| `test_new_conversation_assigns_default_*` | Brak persona_id → pers_lena | rozmowa bez tożsamości | resolve wraca None |
| `test_unknown_persona_is_rejected` | Zła persona → 422 | akceptacja dowolnego id | brak walidacji katalogu |
| `test_pin_password_cvv_never_reach_prompt` | Sekrety poza promptem | wyciek PIN/CVV (R-06) | wyłączenie scrub kluczy |
| `test_full_pan_and_iban_*` | PAN/IBAN zamaskowane | pełny numer w prompcie | wyłączenie regex mask |
| `test_http_bank_client_sends_persona_*` | X-Persona-Id izoluje karty | dane obcej persony | brak nagłówka / zły id |
| `test_http_bank_client_requires_auth_*` | Zły token → błąd | wywołanie bez auth | połykanie 401 |

## Graft

Niedostępny; orientacja przez `rg` i docs.
