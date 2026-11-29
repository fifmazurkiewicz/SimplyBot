# Progress — s2-mb-02-mock-bank-actions

- **Status:** in progress
- **Branch:** `feat/s2-mock-bank-actions` (z `origin/feat/s1-persona-flow`)
- **Spec/plan:** zaakceptowane przez koordynatora (upoważnienie właściciela).

## Plan (krótki)

Zakres P0 z `docs/actions.md` poza tym, co jest z MB-01 (`list_cards`, `block_card`):

| Akcja | Narzędzia dodane w MB-02 |
|---|---|
| A-10 saldo | `list_accounts`, `get_balance` (odczyty) |
| A-11 ostatnie transakcje | `list_transactions` (odczyt) |
| A-18 odblokowanie dostępu | `get_access_status` (odczyt), `unlock_access` prepare/commit |
| A-19 reset hasła | `send_password_reset` prepare/commit (link nie wychodzi z mock-banku) |
| A-26/A-27 | `find_transactions` (odczyt), `protective_lock` prepare/commit, atomowo |
| A-30 | brak narzędzi (eskalacja w bot-core) |

Decyzje:
- Wspólny helper `tools/confirm.py` (prepare → `confirmation_id`, commit z TTL, idempotencją, kontrolą
  właściciela i nazwy narzędzia); `block_card` przepięty na niego bez zmiany kontraktu.
- Kwoty jako `amount_minor` (int) + `currency`; bot-core formatuje.
- `protective_lock(reason=fraud_report)`: wszystkie aktywne karty → `temp_blocked` + dostęp → `locked`.
  `protective_lock(reason=suspicious_transaction, transaction_ref, card_ref?)`: karta → `temp_blocked`
  (jeśli podana) + wpis w `disputes`. Jedna transakcja SQLite: błąd = brak zmian.
- Seed rozszerzony (konta, transakcje, access dla wszystkich), ładowany idempotentnie (`INSERT OR IGNORE`).
- `commit` re-waliduje stan (zmiana między prepare a commit → `invalid_state`).

## Scenariusze ryzyka (impact/likelihood — do potwierdzenia przez właściciela)

| Scenariusz | Impact | Likelihood | Test |
|---|---|---|---|
| Klient widzi/zmienia cudze konto, kartę, transakcję (`not_owner`) | high | medium | per narzędzie |
| `protective_lock` zmienia połowę stanu (karty bez dostępu) | high | low | atomowość, odmowa całości |
| Podwójny commit powtarza akcję / commit po TTL wykonuje akcję | high | medium | idempotencja + wygaśnięcie |
| Potwierdzenie jednego narzędzia użyte w innym | high | low | test cross-tool |
| Link resetu/PIN wyciekają w odpowiedzi | high | low | asercja braku pól |

## Log

| When | What |
|---|---|
| 2026-11-29 | Plan zaakceptowany przez koordynatora. Implementacja: `tools/confirm.py` (wspólne prepare/commit), `accounts.py`, `access.py`, `protective_lock.py`, schemat + seed (accounts, transactions, disputes, password_resets), router. |
| 2026-11-29 | Testy: 186 pytest zielone (w tym 39 nowych mock-bank: sukces, not_owner, invalid_state, idempotencja, wygaśnięcie, atomowość protective_lock, cross-tool/konwersacja); ruff, ruff format, mypy czyste. |
| 2026-11-29 | Implementation-review (drugi przebieg własny, NIEniezależny): `commit` re-waliduje stan; potwierdzenie przypięte do narzędzia/rozmowy/persony; brak linku w wyniku resetu hasła; SQL tylko parametryzowany (stałe fragmenty z noqa S608). Uwagi: audit `find_transactions` zapisuje frazę `counterparty` od klienta (do rozważenia maskowanie przy VA/CORE); celowego „mutation break” nie wykonano. |
| 2026-11-29 | Roadmap MB-02 → In review, kanban odświeżony. Do potwierdzenia przez właściciela: oceny ryzyka powyżej. |
