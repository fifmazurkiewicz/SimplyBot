# Evidence — core-06-state-machine

## Commands

| Command | Result |
|---|---|
| `uv run pytest services/bot-core` | 52 passed (po REV-001/004) |
| `uv run ruff check services/bot-core` | All checks passed |
| `uv run ruff format --check` / format | OK |
| `uv run mypy services/bot-core` | Success, 33 files |
| Deliberate break: usunięcie gate zgody przed commit | `test_refusal_does_not_commit` RED → restore GREEN |

## Regression table (behavioral-tests)

| Test | Behavior | Regression caught |
|---|---|---|
| happy_path_single_card… | Marek: list→prepare→tak→commit, status blocked | Commit bez ścieżki / zły status |
| multi_card_select… | Lena: wybór last4, tylko ta karta blocked | Zły wybór / blokada obu |
| refusal_does_not_commit | „nie” → brak commit | Samopotwierdzenie (R-04) |
| ttl_expiry_blocks_commit | Po TTL lokalnym „tak” nie commit | Ignorowanie wygaśnięcia |
| not_owner_prepare… | Cudzy card_ref → komunikat, bez sukcesu | Bypass właściciela |
| invalid_state_already_blocked | Prepare na blocked → invalid_state | Ponowne zastrzeżenie |
| commit_idempotent_via_bank | Podwójny commit ten sam id | Podwójna mutacja |
| confirmation_id_never_leaks… | Brak conf_ w zdaniach | Wyciek confirmation_id |
| unclear_consent_keeps_awaiting | Niejasne → dopytanie, karta active | Commit przy unclear |
| commit_timeout_queries… | Timeout commit → 1× GET, bez retry, uncertain | Podwójny commit / fałszywe „nie udało się” (R-10) |
| run_turn_continues_active… | Hook turns: „tak” → action, bez knowledge | Regresja styku turns↔flow |

## Graft

Niedostępny (`Permission denied`); użyto docs + `rg`.
