# Progress — core-06-state-machine

- **Status:** done — domknięcie luk verification (partial → verified); **zaakceptowane przez koordynatora**
- **Branch:** `feat/s1-persona-flow`
- **Worktree:** `/Users/Filip/dev/SimplyBot/.worktrees/cursor`
- **Change-id follow-up:** `core-06-07-verification-close`

## Log

| When | What |
|---|---|
| 2026-11-29 | Frame → research → decisions → plan (self plan-review OK). |
| 2026-11-29 | Implementacja `flows/`, BankClient GET confirmation + Fake prepare/commit. |
| 2026-11-29 | Minimalny hook `turns.py` + wiring `main.py`. |
| 2026-11-29 | Testy ASGI block_card; deliberate break consent → RED. |
| 2026-11-29 | Implementation-review: REVISE (REV-001…004). |
| 2026-11-29 | Fix: R-10 timeout test, turns hook test; roadmap Done; APPROVE. |
| 2026-11-29 | Commit + push `feat/s1-persona-flow`. |
| 2026-11-29 | Independent review: REVISE. Spec/plan Fix now zaakceptowane przez koordynatora. |
| 2026-11-29 | Fix REV-01 consent; REV-03 lock+committing; REV-04 ToolCallError→GET; REV-05 R-10 real commit; REV-06 effect prompt; REV-07 clarify limit; REV-08 monotonic. REV-02: roadmap „Done — wpięcie w CORE-05”. |
| 2026-11-29 | Weryfikacja claude (`reviews/verification.md`): approve z lukami partial. Spec/plan domknięcia **zaakceptowane przez koordynatora** — kontynuacja bez bramki. |
| 2026-11-29 | Domknięcie: `_FREE_SECRET` (PIN to…), wyjątek continue_flow→odpowiedź, FlowStateStore TTL+monotonic, Fake clock, testy bank-expiry / not-owner public / race audit / R-10 ReadTimeout. |
| 2026-11-29 | Implementation-review (niezależny agent): APPROVE — `reviews/implementation-review-verification-close.md`. 143 pytest / ruff / mypy zielone. |

## Plan domknięcia (zaakceptowane przez koordynatora)

1. Maskowanie tekstu swobodnego: warianty `PIN to 9911`, `kod cvv jest 123`.
2. `continue_active_flow`: wyjątek → log bezpieczny + `technical_problem` (bez classify).
3. `FlowStateStore`: `time.monotonic` + wygaszanie wpisów; FakeBankClient TTL na tym samym zegarze.
4. Testy: bank `confirmation_expired`, not-owner bez `_prepare_block`, wyścig z audit commit count, R-10 `httpx.ReadTimeout`.
5. Dyspozycje partial → verified; verification.md w commit; CI PR #4.
