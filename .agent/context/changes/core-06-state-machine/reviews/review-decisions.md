# Review decisions — core-06-state-machine (implementation-review)

Źródło: `reviews/implementation-review.md` (2026-11-29).

## REV-001 — Brak testu behawioralnego R-10 (timeout commit → get_confirmation)

- Finding: `implementation-review.md` REV-001
- Severity: medium
- Impact: plan fidelity, correctness (R-10)
- Decision: Fix now
- Owner: implementer
- Rationale: Kod ścieżki uncertain istnieje, ale `docs/testing-strategy.md` wymaga integracji dla R-10.
- Status: done
- Follow-up: `test_commit_timeout_queries_confirmation_once_without_retry`
- Evidence: 52 pytest green; evidence.md
- Re-evaluation trigger: n/a

## REV-002 — Roadmap CORE-06 Done przed zamknięciem review

- Finding: `implementation-review.md` REV-002
- Severity: medium
- Impact: plan fidelity, operations
- Decision: Fix now
- Owner: implementer
- Rationale: najpierw In progress; Done dopiero po zamknięciu findingów.
- Status: done
- Follow-up: roadmap → Done po approve
- Evidence: `docs/roadmap.md` + kanban
- Re-evaluation trigger: n/a

## REV-003 — Moduł flows/ i testy niecommitowane (untracked)

- Finding: `implementation-review.md` REV-003
- Severity: medium
- Impact: operations (merge, CI)
- Decision: Fix now
- Owner: implementer
- Rationale: commit + push na `feat/s1-persona-flow`
- Status: done
- Follow-up: commit w tej sesji
- Evidence: git log / status po push
- Re-evaluation trigger: n/a

## REV-004 — Brak testu integracji run_turn + continue_flow

- Finding: `implementation-review.md` REV-004
- Severity: low
- Impact: correctness (styk turns ↔ engine)
- Decision: Fix now
- Owner: implementer
- Rationale: `test_run_turn_continues_active_block_card_flow_without_knowledge`
- Status: done
- Follow-up: dodany test w `test_bot_core_turns.py`
- Evidence: 52 pytest green
- Re-evaluation trigger: n/a

## Independent review (2026-11-29) — `reviews/independent-review.md`

Dyspozycja koordynatora: REV-01 i REV-03…05 Fix now; REV-02 → status „Done — wpięcie w CORE-05”; REV-06…08 Fix now (małe).

## IND-REV-01 — „tak, ale nie…” jako zgoda

- Finding: independent-review REV-01
- Severity: blocker
- Decision: Fix now
- Status: verified
- Evidence: `consent.py` bez heurystyki pierwszego słowa; denial tokens; `test_flows_consent.py`

## IND-REV-02 — brak wywołującego start_flow

- Finding: independent-review REV-02
- Severity: major
- Decision: Fix now (status roadmap)
- Status: done
- Evidence: CORE-05 `router.dispatch` → `FlowEngine.start_flow`; test `test_action_route_runs_full_block_card_flow_via_turns`; roadmap CORE-06 Done

## IND-REV-03 — wyścig tur

- Finding: independent-review REV-03
- Severity: major
- Decision: Fix now
- Status: verified
- Evidence: faza `committing` + `asyncio.Lock`; test parallel tak/nie z audytem commitów i wykluczeniem sprzecznych odpowiedzi

## IND-REV-04 — ToolCallError commit → GET

- Finding: independent-review REV-04
- Severity: major
- Decision: Fix now
- Status: verified
- Evidence: `(TimeoutError, ToolCallError)` → `_uncertain_after_commit_timeout`; test `httpx.ReadTimeout` po commit

## IND-REV-05 — testy R-10 / idempotencja

- Finding: independent-review REV-05
- Severity: major
- Decision: Fix now
- Status: verified
- Note: verification.md → verified (partial); zamknięte 2026-11-29
- Evidence: commit-then-lose; ReadTimeout→GET; bank `confirmation_expired`; not-owner przez `continue_flow`; second tak po completed

## IND-REV-06 — prompt z effect

- Finding: independent-review REV-06
- Severity: minor
- Decision: Fix now
- Status: verified
- Evidence: `confirm_block_from_effect` + mismatch → technical

## IND-REV-07 — limit dopytań / wyjątek continue_flow

- Finding: independent-review REV-07
- Severity: minor
- Decision: Fix now
- Status: verified
- Note: verification.md → verified (partial) (turns połykał wyjątek); zamknięte 2026-11-29
- Evidence: `clarify_attempts` ≥ 2 → cancelled; `continue_active_flow` → log + `technical_problem` (bez classify)

## IND-REV-08 — monotonic clock / Fake conversation_id / store TTL

- Finding: independent-review REV-08
- Severity: minor
- Decision: Fix now
- Status: verified
- Note: verification.md → verified (partial) (brak wygaszania store); zamknięte 2026-11-29
- Evidence: engine + Fake + `FlowStateStore` na `time.monotonic`; Fake sprawdza `conversation_id`; TTL store + test expiry
