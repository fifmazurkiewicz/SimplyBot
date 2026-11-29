# Evidence — core-06-state-machine

## Commands (verification close 2026-11-29)

| Command | Result |
|---|---|
| `uv run ruff check .` | All checks passed |
| `uv run ruff format --check .` | 156 files already formatted |
| `uv run mypy` | Success, 59 source files |
| `uv run pytest` | **143 passed**, 23 subtests passed |

## Earlier

| Command | Result |
|---|---|
| `uv run pytest services/bot-core` | 52 passed (po REV-001/004) |
| Deliberate break: usunięcie gate zgody przed commit | `test_refusal_does_not_commit` RED → restore GREEN |

## Regression table (behavioral-tests) — verification close

| Test | Behavior | Regression caught |
|---|---|---|
| free_text_secret_variants… | `PIN to 9911` / `kod cvv jest 123` → `[ukryte]` | Słaby regex filled |
| bank_side_confirmation_expired… | TTL banku przy żywym lokalnym → expired, karta active | Brak ścieżki bank expired |
| not_owner_prepare_via_public… | continue_flow + cudzy ref → not_owner | Tylko prywatne `_prepare_block` |
| parallel_tak_and_nie… | audit commit ok ≤1; brak zastrzegłam+odmowa | Słabe asercje wyścigu |
| commit_read_timeout_after… | ReadTimeout po commit → GET, 1× commit | Brak ścieżki httpx |
| run_turn_continue_flow_exception… | wyjątek → problem techniczny, bez knowledge | Połknięty wyjątek → classify |
| flow_state_store_expires… | monotonic + TTL → get None | Wycieki wpisów w store |

## Graft

Niedostępny (`Permission denied`); użyto docs + `rg`.
